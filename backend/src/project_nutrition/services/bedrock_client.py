"""Bedrock client: one place for model choice, throttling retries, token counting and the privacy check.

How an agent uses it:
    client = BedrockClient(BedrockSettings.from_env())
    produce = client.producer("meal_planner", "planner", SYSTEM_PROMPT, build_prompt, MealPlannerOutput)
    plan = produce_valid("meal_planner", produce, MealPlannerOutput, log=log)

Retry rules:
- Strands has its own retry that waits 4, 8, 16, 32 seconds or more (up to 6 attempts). That is what made some
  spike calls take over two minutes. It is switched off here (max_attempts=1) so there is one retry loop.
- Only "too many requests" errors are retried here: up to 5 attempts, waiting about 5, 10, 20 and 30 seconds
  (plus up to 1 second of random extra). The Bedrock limit is counted per minute, so a wait of about a minute in
  total is what it takes for a free slot. A live run with 3 groups at once showed that 14 seconds was not enough.
- Any other error is raised at once. The pipeline decides what to do with it (see safety_workflow.py).
"""
import hashlib
import json
import random
import time
from contextlib import contextmanager
from threading import Lock
from typing import Callable, Optional, Type

from pydantic import BaseModel

from project_nutrition.services.call_log import CallRecord
from project_nutrition.services.privacy import PrivacyError, check_no_personal_data
from project_nutrition.services.settings import BedrockSettings
from project_nutrition.services.usage import UsageTracker

THROTTLE_CODES = {"ThrottlingException", "TooManyRequestsException"}


class BedrockThrottled(RuntimeError):
    """Bedrock kept answering "too many requests" after every retry."""


def is_throttling(exc: BaseException) -> bool:
    """True if the error, or the error that caused it, is a "too many requests" error."""
    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        if "Throttl" in type(exc).__name__:
            return True
        response = getattr(exc, "response", None)
        if isinstance(response, dict) and response.get("Error", {}).get("Code") in THROTTLE_CODES:
            return True
        exc = exc.__cause__ or exc.__context__
    return False


def build_model(settings: BedrockSettings, kind: str):
    """Create a Strands Bedrock model. Uses the AWS profile locally and the function role in Lambda."""
    import boto3
    from strands.models import BedrockModel

    session = boto3.Session(profile_name=settings.profile, region_name=settings.region)
    return BedrockModel(model_id=settings.model_id(kind), temperature=settings.temperature,
                        max_tokens=settings.max_tokens, boto_session=session)


def default_agent_factory(model, system_prompt: str):
    from strands import Agent, ModelRetryStrategy

    return Agent(model=model, system_prompt=system_prompt, callback_handler=None,
                 retry_strategy=ModelRetryStrategy(max_attempts=1))


class BedrockClient:
    def __init__(self, settings: BedrockSettings, usage: Optional[UsageTracker] = None, *,
                 model_factory: Optional[Callable] = None, agent_factory: Optional[Callable] = None,
                 sleep: Callable[[float], None] = time.sleep, jitter: Optional[Callable[[], float]] = None,
                 max_attempts: int = 5, base_delay: float = 5.0, max_delay: float = 30.0):
        self.settings = settings
        self.usage = UsageTracker() if usage is None else usage
        self._model_factory = model_factory or (lambda kind: build_model(settings, kind))
        self._agent_factory = agent_factory or default_agent_factory
        self._sleep = sleep
        self._jitter = jitter or (lambda: random.uniform(0, 1))
        self.max_attempts = max_attempts
        self.base_delay = base_delay
        self.max_delay = max_delay
        self._models: dict = {}
        self._listeners: list = []
        self._listeners_lock = Lock()

    @contextmanager
    def record_calls(self):
        """Collect a CallRecord for every model call made inside the block. Used by the run log (NFR-REL-03).

        with client.record_calls() as calls:
            ...      # calls fills up as models are called
        """
        calls: list = []
        with self._listeners_lock:
            self._listeners.append(calls.append)
        try:
            yield calls
        finally:
            with self._listeners_lock:
                self._listeners.remove(calls.append)

    def _emit(self, record: CallRecord) -> None:
        with self._listeners_lock:
            listeners = list(self._listeners)
        for listener in listeners:
            listener(record)

    def _model(self, kind: str):
        if kind not in self._models:
            self.settings.model_id(kind)  # raises a clear error for an unknown kind
            self._models[kind] = self._model_factory(kind)
        return self._models[kind]

    def _delay(self, attempt: int) -> float:
        return min(self.max_delay, self.base_delay * 2 ** (attempt - 1)) + self._jitter()

    def _record(self, agent_name: str, kind: str, result) -> None:
        usage = getattr(getattr(result, "metrics", None), "accumulated_usage", None) or {}
        self.usage.record(agent_name, kind, self.settings.model_id(kind),
                          usage.get("inputTokens", 0), usage.get("outputTokens", 0))

    def run(self, agent_name: str, kind: str, system_prompt: str, prompt: str, schema: Type[BaseModel]) -> dict:
        """Call the model once (with throttling retries) and return the answer as a dictionary.

        The dictionary still goes through parse_agent_output(), which is the single place that checks output.
        Every call, successful or not, is passed to the listeners of record_calls().
        """
        check_no_personal_data(system_prompt, prompt)
        started, clock_start = time.time(), time.perf_counter()
        sha = hashlib.sha256(system_prompt.encode("utf-8")).hexdigest()[:12]

        def record(output, error, usage, attempts):
            self._emit(CallRecord(
                agent=agent_name, kind=kind, model_id=self.settings.model_id(kind), system_sha=sha, prompt=prompt,
                output=output, error=error, input_tokens=int(usage.get("inputTokens", 0)),
                output_tokens=int(usage.get("outputTokens", 0)), started=started,
                milliseconds=round((time.perf_counter() - clock_start) * 1000), attempts=attempts))

        last_error = None
        for attempt in range(1, self.max_attempts + 1):
            try:
                agent = self._agent_factory(self._model(kind), system_prompt)
                result = agent(prompt, structured_output_model=schema)
            except Exception as exc:
                if not is_throttling(exc):
                    record(None, f"{type(exc).__name__}: {exc}", {}, attempt)
                    raise
                last_error = exc
                if attempt < self.max_attempts:
                    self._sleep(self._delay(attempt))
                continue
            self._record(agent_name, kind, result)
            usage = getattr(getattr(result, "metrics", None), "accumulated_usage", None) or {}
            answer = getattr(result, "structured_output", None)
            if answer is None:
                record(None, "the model returned no structured output", usage, attempt)
                raise ValueError(f"{agent_name}: the model returned no structured output.")
            output = answer.model_dump()
            try:                       # a reply is untrusted too: an email in it would travel on to the next prompt
                check_no_personal_data(json.dumps(output, ensure_ascii=False))
            except PrivacyError:
                record(None, "PrivacyError: the reply contains an email address", usage, attempt)
                raise PrivacyError(f"{agent_name}: the reply contains an email address. Do not include email addresses.")
            record(output, None, usage, attempt)
            return output
        record(None, f"BedrockThrottled after {self.max_attempts} attempts", {}, self.max_attempts)
        raise BedrockThrottled(
            f"{agent_name}: Bedrock was too busy after {self.max_attempts} attempts. Try again in a minute.") from last_error

    def producer(self, agent_name: str, kind: str, system_prompt: str,
                 build_prompt: Callable[[Optional[list]], str], schema: Type[BaseModel]) -> Callable:
        """Return produce(feedback) for produce_valid(). build_prompt(feedback) writes the prompt text."""
        def produce(feedback):
            return self.run(agent_name, kind, system_prompt, build_prompt(feedback), schema)
        return produce
