"""A fake Bedrock model for tests. Answers come from lists, so no AWS call is made.

Calls are sorted into "generate" and "fix" by the system prompt: a fix call has the "Fix mode" section in it.
An answer can be a payload (a dictionary), an exception to raise, or a function of the prompt.
"""
from project_nutrition.services import BedrockClient, BedrockSettings


class Result:
    def __init__(self, output, tokens_in=500, tokens_out=400):
        self.structured_output = output
        self.metrics = type("M", (), {"accumulated_usage": {"inputTokens": tokens_in, "outputTokens": tokens_out}})()


class FakeBedrock:
    def __init__(self, generate, fix=()):
        self.answers = {"generate": list(generate), "fix": list(fix)}
        self.prompts = {"generate": [], "fix": []}
        self.systems = {"generate": [], "fix": []}
        self.schemas = {"generate": [], "fix": []}

    def client(self) -> BedrockClient:
        outer = self

        class Agent:
            def __init__(self, system):
                self.system = system

            def __call__(self, prompt, structured_output_model=None):
                route = "fix" if "Fix mode" in self.system else "generate"
                outer.prompts[route].append(prompt)
                outer.systems[route].append(self.system)
                outer.schemas[route].append(structured_output_model)
                options = outer.answers[route]
                outcome = options[min(len(outer.prompts[route]), len(options)) - 1]
                if callable(outcome):
                    outcome = outcome(prompt)
                if isinstance(outcome, BaseException):
                    raise outcome
                return Result(structured_output_model.model_validate(outcome))

        settings = BedrockSettings(region="us-east-1", planner_model_id="sonnet", fast_model_id="haiku")
        return BedrockClient(settings, model_factory=lambda kind: kind, agent_factory=lambda model, system: Agent(system),
                             sleep=lambda seconds: None)


# ---------------------------------------------------------------------------------------------- whole pipeline
import re
from threading import Lock


def _names_after(prompt, start, end):
    section = prompt.split(start, 1)[1].split(end, 1)[0]
    return re.findall(r"^- (.+?):", section, re.M)


def default_planner(prompt):
    """28 safe meals: 14 dishes, each used twice."""
    slots = ["breakfast", "lunch", "dinner", "snack"]
    meals = [{"day": d, "slot": s, "name": f"Dish {chr(65 + (((d - 1) * 4 + n) % 14))}",
              "key_ingredients": ["rice", "toor dal", "turmeric powder"], "est_cost_inr": 100}
             for d in range(1, 8) for n, s in enumerate(slots)]
    return {"meals": meals}


def default_ingredient(prompt):
    names = _names_after(prompt, "Dishes:", "Return one entry")
    return {"dishes": [{"dish_name": n, "ingredients": [
        {"name": "rice", "quantity": 0.2, "unit": "kg"}, {"name": "toor dal", "quantity": 0.1, "unit": "kg"},
        {"name": "turmeric powder", "quantity": 2, "unit": "gram"}]} for n in names]}


def default_recipe(prompt):
    names = _names_after(prompt, "Dishes (amounts", "Return one recipe")
    return {"recipes": [{"dish_name": n, "steps": ["Wash the rice and dal.", "Cook them together until soft."],
                         "prep_min": 10, "cook_min": 20, "servings": 4} for n in names]}


def targets_in(prompt):
    """(day, slot, old dish name or None) for each meal listed in a replace request."""
    return [(int(d), slot, (old or None)) for d, slot, old in
            re.findall(r"^- Day (\d) (\w+): currently (?!empty\.)(.+?)\. Choose", prompt, re.M)] + \
           [(int(d), slot, None) for d, slot in re.findall(r"^- Day (\d) (\w+): currently empty\.", prompt, re.M)]


def default_replace(prompt):
    """A new, different dish for every meal asked for: 'Fresh 2-lunch', then 'Fresh 2-lunch b' if that is taken."""
    meals = []
    for d, s, old in targets_in(prompt):
        name = f"Fresh {d}-{s}"
        while old and old.lower() == name.lower():
            name += " b"
        meals.append({"day": d, "slot": s, "name": name, "key_ingredients": ["rice", "toor dal"], "est_cost_inr": 90})
    return {"meals": meals}


class PipelineFake:
    """Fake Bedrock for the whole pipeline. Each call goes to a handler chosen by (schema, fix mode).

    A handler is a function of the prompt that returns an answer (a dictionary) or raises an error.
    Handlers that are not given use safe default answers, and a fix call with no handler raises an error."""

    def __init__(self, planner=default_planner, ingredient=default_ingredient, recipe=default_recipe,
                 plan_fix=None, ingredient_fix=None, recipe_fix=None, plan_replace=default_replace):
        from project_nutrition.schemas import FullWeekPlannerOutput, IngredientAgentOutput, MealPlannerOutput, RecipeBatchDraft
        self.handlers = {(FullWeekPlannerOutput, False): planner, (IngredientAgentOutput, False): ingredient,
                         (RecipeBatchDraft, False): recipe, (MealPlannerOutput, True): plan_fix, (MealPlannerOutput, False): plan_replace,
                         (IngredientAgentOutput, True): ingredient_fix, (RecipeBatchDraft, True): recipe_fix}
        self.calls = []
        self._lock = Lock()

    def count(self, schema_name, fix=False):
        return sum(1 for s, f, _ in self.calls if s.__name__ == schema_name and f == fix)

    def client(self) -> BedrockClient:
        outer = self

        class Agent:
            def __init__(self, system):
                self.fix = "Fix mode" in system

            def __call__(self, prompt, structured_output_model=None):
                with outer._lock:
                    outer.calls.append((structured_output_model, self.fix, prompt))
                handler = outer.handlers[(structured_output_model, self.fix)]
                if handler is None:
                    raise RuntimeError("no fix handler in this test")
                outcome = handler(prompt)
                return Result(structured_output_model.model_validate(outcome))

        settings = BedrockSettings(region="us-east-1", planner_model_id="sonnet", fast_model_id="haiku")
        return BedrockClient(settings, model_factory=lambda kind: kind, agent_factory=lambda model, system: Agent(system),
                             sleep=lambda seconds: None)


def raises(message):
    """A handler that always fails, to test what happens when a model is down."""
    def handler(prompt):
        raise RuntimeError(message)
    return handler
