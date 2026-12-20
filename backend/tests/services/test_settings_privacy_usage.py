import pytest

from project_nutrition.services import (
    BedrockSettings, ConfigError, PrivacyError, UsageTracker, check_no_personal_data, load_env_file, redact_emails)

BASE = {"BEDROCK_MODEL_PLANNER": "sonnet-id", "BEDROCK_MODEL_FAST": "haiku-id"}


# ---------------------------------------------------------------- settings
def test_settings_from_env_with_defaults():
    s = BedrockSettings.from_env(dict(BASE))
    assert (s.region, s.planner_model_id, s.fast_model_id, s.profile) == ("us-east-1", "sonnet-id", "haiku-id", None)
    assert s.temperature == 0.3 and s.max_tokens == 16000


def test_settings_uses_optional_values():
    s = BedrockSettings.from_env({**BASE, "AWS_REGION": "ap-south-1", "AWS_PROFILE": "dev",
                                  "BEDROCK_TEMPERATURE": "0.1", "BEDROCK_MAX_TOKENS": "4000"})
    assert (s.region, s.profile, s.temperature, s.max_tokens) == ("ap-south-1", "dev", 0.1, 4000)


def test_missing_model_ids_are_named_in_the_error():
    with pytest.raises(ConfigError) as exc:
        BedrockSettings.from_env({"AWS_REGION": "us-east-1"})
    assert "BEDROCK_MODEL_PLANNER" in str(exc.value) and "BEDROCK_MODEL_FAST" in str(exc.value)


def test_blank_model_id_counts_as_missing():
    with pytest.raises(ConfigError):
        BedrockSettings.from_env({**BASE, "BEDROCK_MODEL_FAST": "   "})


@pytest.mark.parametrize("name,value", [("BEDROCK_TEMPERATURE", "hot"), ("BEDROCK_TEMPERATURE", "2"),
                                        ("BEDROCK_MAX_TOKENS", "many"), ("BEDROCK_MAX_TOKENS", "0")])
def test_bad_numbers_are_rejected(name, value):
    with pytest.raises(ConfigError, match=name):
        BedrockSettings.from_env({**BASE, name: value})


def test_model_id_by_kind():
    s = BedrockSettings.from_env(dict(BASE))
    assert s.model_id("planner") == "sonnet-id" and s.model_id("fast") == "haiku-id"
    with pytest.raises(ConfigError):
        s.model_id("giant")


def test_load_env_file_reads_values_and_keeps_existing(tmp_path):
    f = tmp_path / ".env"
    f.write_text("# comment\n\nAWS_REGION=us-east-1\nexport BEDROCK_MODEL_FAST='haiku-id'\nBEDROCK_MODEL_PLANNER=\"old\"\n")
    env = {"BEDROCK_MODEL_PLANNER": "already-set"}
    loaded = load_env_file(f, env)
    assert env == {"BEDROCK_MODEL_PLANNER": "already-set", "AWS_REGION": "us-east-1", "BEDROCK_MODEL_FAST": "haiku-id"}
    assert "BEDROCK_MODEL_PLANNER" not in loaded


def test_missing_env_file_is_fine(tmp_path):
    assert load_env_file(tmp_path / "nope.env", {}) == {}


def test_env_example_has_the_names_the_settings_read(tmp_path):
    from pathlib import Path
    text = (Path(__file__).parents[3] / ".env.example").read_text()
    env = {}
    load_env_file(Path(__file__).parents[3] / ".env.example", env)
    assert BedrockSettings.from_env(env).planner_model_id.startswith("us.anthropic.claude-sonnet")
    assert "Never commit .env" in text


# ---------------------------------------------------------------- privacy
@pytest.mark.parametrize("text", ["write to mom@example.com", "a.b+c@sub.domain.co.in", "x@y.io"])
def test_emails_are_blocked(text):
    with pytest.raises(PrivacyError) as exc:
        check_no_personal_data("fine text", text)
    assert "@" not in str(exc.value)  # the error never repeats the address


@pytest.mark.parametrize("text", ["Family of 4, vegetarian, nut allergy", "Mother (38), age 38", "price @ 40 per kg", ""])
def test_normal_text_passes(text):
    check_no_personal_data(text)


def test_redact_emails_for_logs():
    assert redact_emails("contact a@b.com or c@d.org now") == "contact [email removed] or [email removed] now"


# ---------------------------------------------------------------- usage
def test_usage_totals_and_per_agent():
    u = UsageTracker()
    u.record("meal_planner", "planner", "s", 1000, 2000)
    u.record("recipe", "fast", "h", 500, 700)
    u.record("recipe", "fast", "h", 300, 300)
    assert u.totals() == {"calls": 3, "input_tokens": 1800, "output_tokens": 3000}
    assert u.by_agent()["recipe"] == {"calls": 2, "input_tokens": 800, "output_tokens": 1000}


def test_usage_cost_matches_the_price_table():
    u = UsageTracker()
    u.record("a", "planner", "s", 1_000_000, 0)
    u.record("b", "fast", "h", 0, 1_000_000)
    assert u.cost_usd() == 3.0 + 5.0
    assert u.cost_usd({"planner": (1, 1), "fast": (1, 1)}) == 2.0


def test_the_spike_plan_cost_is_about_ten_cents():
    u = UsageTracker()
    u.record("meal_planner", "planner", "s", 963, 2298)
    u.record("ingredient", "fast", "h", 2398, 2341)
    u.record("recipe", "fast", "h", 6711, 7972)
    assert 0.09 < u.cost_usd() < 0.13


def test_usage_tracker_is_safe_across_threads():
    from concurrent.futures import ThreadPoolExecutor
    u = UsageTracker()
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(lambda _: u.record("a", "fast", "h", 1, 1), range(200)))
    assert u.totals()["calls"] == 200


# ---------------------------------------------------------------- redact_secrets and scrub
from project_nutrition.services import redact_secrets, scrub  # noqa: E402


@pytest.mark.parametrize("text", [
    "key AKIAABCDEFGHIJKLMNOP here", "password=hunter2", "Password: hunter2", "api_key = abc123", "token:abc.def.ghi",
    "Authorization: Bearer abcdefghijklmnop12345", "aws secret=wJalrXUtnFEMI"])
def test_secrets_are_removed(text):
    cleaned = redact_secrets(text)
    assert "[secret removed]" in cleaned
    for leaked in ("AKIAABCDEFGHIJKLMNOP", "hunter2", "abc123", "abcdefghijklmnop12345", "wJalrXUtnFEMI"):
        assert leaked not in cleaned


@pytest.mark.parametrize("text", ["Plan 7 days of meals for a family of 4", "toor dal 0.13 kg", "tokenised rice", ""])
def test_ordinary_text_is_left_alone(text):
    assert redact_secrets(text) == text


def test_scrub_removes_emails_and_secrets_and_cuts_long_text():
    out = scrub("mail a@b.com, password=x1, ok")
    assert "a@b.com" not in out and "x1" not in out and "ok" in out
    cut = scrub("x" * 100, limit=10)
    assert cut.startswith("x" * 10) and "cut, 90 more characters" in cut
    assert scrub("short") == "short"


# ---------------------------------------------------------------- speed: long text must not hang
import time  # noqa: E402


@pytest.mark.parametrize("text", ["p" * 500_000, "a." * 250_000, "x-" * 250_000, ("word " * 100_000), "a" * 100_000 + "@"])
def test_long_text_without_an_email_is_checked_quickly(text):
    started = time.perf_counter()
    check_no_personal_data(text)
    assert time.perf_counter() - started < 2.0


def test_scrub_of_huge_text_is_quick_and_still_finds_emails():
    started = time.perf_counter()
    out = scrub("p" * 500_000 + " mail me@x.com")
    assert time.perf_counter() - started < 2.0


def test_a_very_long_name_before_an_email_is_still_found():
    assert "[email removed]" in redact_emails("a" * 100_000 + "@b.com")
    with pytest.raises(PrivacyError):
        check_no_personal_data("z" * 50_000 + "@host.org")
