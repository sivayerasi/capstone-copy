"""Keep personal data out of model prompts (NFR-SEC-06). Email addresses are never sent."""
import re

# The lookbehind makes a match start only at the beginning of a run of name characters. Without it, a long run of
# letters with no @ is rescanned from every position, which is very slow (a 500,000 character text took minutes).
_EMAIL = re.compile(r"(?<![A-Za-z0-9._%+\-])[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}")


class PrivacyError(ValueError):
    """A prompt contains personal data. The message never repeats the data itself."""


def contains_email(text: str) -> bool:
    return bool(_EMAIL.search(text))


def redact_emails(text: str) -> str:
    """Replace email addresses, for example before writing text to a log."""
    return _EMAIL.sub("[email removed]", text)


_SECRET_PATTERNS = [
    re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),                                        # AWS access key id
    re.compile(r"(?i)\b(?:secret|token|password|passwd|api[_-]?key|authorization)\b\s*[:=]\s*(?:bearer\s+)?\S+"),
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-]{12,}"),
]


def redact_secrets(text: str) -> str:
    """Replace anything that looks like a key, token or password."""
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub("[secret removed]", text)
    return text


def scrub(text: str, limit: int = 60_000) -> str:
    """Make text safe to store in the run log: no emails, no secrets, and not longer than `limit` characters."""
    text = redact_secrets(redact_emails(text))
    return text if len(text) <= limit else text[:limit] + f" ...[cut, {len(text) - limit} more characters]"


def check_no_personal_data(*texts: str) -> None:
    for text in texts:
        if text and contains_email(text):
            raise PrivacyError("The prompt contains an email address. Remove it before calling the model.")
