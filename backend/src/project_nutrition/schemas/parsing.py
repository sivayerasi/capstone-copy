"""Check agent output against its schema before it goes to the next step (FR-SAF-06, NFR-REL-01)."""
import json
import re
from typing import Type, TypeVar, Union

from pydantic import BaseModel, ValidationError

from project_nutrition.schemas.errors import friendly_errors

M = TypeVar("M", bound=BaseModel)

_FENCE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL | re.IGNORECASE)


class AgentOutputError(ValueError):
    """Agent output is not valid JSON or does not follow the schema. Callers retry, then report."""

    def __init__(self, message: str, problems: list[str] | None = None):
        super().__init__(message)
        self.problems = problems or []


def parse_agent_output(model: Type[M], raw: Union[str, bytes, dict, list]) -> M:
    """Return a validated model, or raise AgentOutputError with short, readable problems."""
    data = raw
    if isinstance(raw, (str, bytes)):
        text = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw
        fenced = _FENCE.match(text)
        if fenced:
            text = fenced.group(1)
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise AgentOutputError(f"Output is not valid JSON ({exc.msg} at position {exc.pos}).") from exc
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        problems = friendly_errors(exc)
        shown = "; ".join(problems[:5])
        more = f" (and {len(problems) - 5} more)" if len(problems) > 5 else ""
        raise AgentOutputError(f"Output does not follow the {model.__name__} schema: {shown}{more}", problems) from exc
