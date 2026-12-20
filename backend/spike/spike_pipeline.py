"""Throwaway spike: time a full 3-agent run (Strands + Bedrock). Not production code."""
import json
import logging
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from typing import List

import boto3
from pydantic import BaseModel
from strands import Agent
from strands.models import BedrockModel

PLANNER_ID = sys.argv[1] if len(sys.argv) > 1 else "us.anthropic.claude-sonnet-4-5-20250929-v1:0"
FAST_ID = sys.argv[2] if len(sys.argv) > 2 else "us.anthropic.claude-haiku-4-5-20251001-v1:0"
import os
WORKERS = int(os.environ.get("WORKERS", "8"))

PROFILE = {
    "members": [
        {"label": "Father", "age": 42, "gender": "M", "allergies": []},
        {"label": "Mother", "age": 38, "gender": "F", "allergies": ["nuts"]},
        {"label": "Child", "age": 9, "gender": "F", "allergies": []},
        {"label": "Grandmother", "age": 70, "gender": "F", "allergies": []},
    ],
    "diet": "vegetarian",
    "region": "South Indian",
    "weekly_budget_inr": 4000,
}
NUT_WORDS = ["nut", "almond", "cashew", "peanut", "groundnut", "walnut", "pistachio", "badam", "kaju"]


class Dish(BaseModel):
    day: int
    slot: str
    name: str
    key_ingredients: List[str]
    est_cost_inr: float


class Plan(BaseModel):
    dishes: List[Dish]


class Item(BaseModel):
    name: str
    quantity: float
    unit: str
    category: str
    price_inr: float


class ShoppingList(BaseModel):
    items: List[Item]
    total_inr: float


class Recipe(BaseModel):
    dish: str
    ingredients: List[str]
    steps: List[str]
    prep_min: int
    cook_min: int
    servings: int


class RecipeBatch(BaseModel):
    recipes: List[Recipe]


def model(model_id):
    return BedrockModel(model_id=model_id, temperature=0.3, max_tokens=16000,
                        boto_session=boto3.Session(region_name="us-east-1"))


usage = {"in": 0, "out": 0}
by = {}


def run(agent_model, system, prompt, schema):
    a = Agent(model=agent_model, system_prompt=system, callback_handler=None)
    r = a(prompt, structured_output_model=schema)
    u = r.metrics.accumulated_usage
    usage["in"] += u.get("inputTokens", 0)
    usage["out"] += u.get("outputTokens", 0)
    k = schema.__name__
    b = by.setdefault(k, [0, 0, 0])
    b[0] += u.get("inputTokens", 0); b[1] += u.get("outputTokens", 0); b[2] += 1
    return r.structured_output


def timed(label, fn):
    t = time.time()
    out = fn()
    print(f"{label}: {time.time() - t:.1f}s", flush=True)
    return out


def main():
    t0 = time.time()
    plan = timed("planner", lambda: run(
        model(PLANNER_ID),
        "You are an Indian meal planner. Obey the diet, region and allergies strictly. Never use an allergen. "
        "Give 7 days x 4 slots (breakfast, lunch, dinner, snack), day 1-7. No dish more than twice in the week.",
        "Family profile:\n" + json.dumps(PROFILE) + "\nReturn the 28-meal plan.", Plan))
    print("meals:", len(plan.dishes))

    shop = timed("ingredient", lambda: run(
        model(FAST_ID),
        "You build one combined shopping list. Merge duplicates, scale to the family size, group categories "
        "(vegetables, grains and pulses, dairy, spices, oils, others), give approximate INR prices and a total.",
        "Family size 4 (2 adults, 1 child, 1 elderly).\nPlan:\n" + plan.model_dump_json(), ShoppingList))

    dishes = sorted({d.name: d for d in plan.dishes}.values(), key=lambda d: d.name)
    fm = model(FAST_ID)

    GROUP = int(os.environ.get("GROUP", "4"))
    groups = [dishes[i:i + GROUP] for i in range(0, len(dishes), GROUP)]

    def recipe_group(g):
        t = time.time()
        r = run(fm, "You write concise South Indian recipes for a family of 4. No nuts.",
                "Write one recipe for each dish:\n" + "\n".join(f"- {d.name}: {d.key_ingredients}" for d in g), RecipeBatch)
        print(f"  group of {len(g)}: {time.time() - t:.0f}s", flush=True)
        return r.recipes

    def all_recipes():
        with ThreadPoolExecutor(WORKERS) as ex:
            return [r for grp in ex.map(recipe_group, groups) for r in grp]

    recipes = timed(f"recipes ({len(dishes)} dishes, {len(groups)} calls)", all_recipes)
    total = time.time() - t0

    blob = (plan.model_dump_json() + shop.model_dump_json() + json.dumps([r.model_dump() for r in recipes])).lower()
    json.dump({"plan": plan.model_dump(), "shopping": shop.model_dump(), "recipes": [r.model_dump() for r in recipes]},
              open("last_run.json", "w"), indent=1)
    import re
    for m in re.finditer(r"[^\"]{0,60}peanut[^\"]{0,60}", blob):
        print("  PEANUT CONTEXT:", m.group(0))
    hits = sorted({m for m in re.findall(r"[a-z]*nut[a-z]*", blob)})
    print(f"\nTOTAL: {total:.1f}s  (target <= 120s)")
    print("per agent [in, out, calls]:", by)
    print(f"tokens in/out: {usage['in']}/{usage['out']}")
    print(f"shopping total INR: {shop.total_inr}  plan est INR: {sum(d.est_cost_inr for d in plan.dishes):.0f}  budget: {PROFILE['weekly_budget_inr']}")
    print("nut-word hits (needs manual look):", hits or "none")


if __name__ == "__main__":
    main()
