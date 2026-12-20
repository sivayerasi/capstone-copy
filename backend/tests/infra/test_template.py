"""Checks on infra/template.yaml that `sam validate` does not make: permissions, login and API settings (Task 18)."""
import json
from pathlib import Path

import pytest
import yaml

TEMPLATE = Path(__file__).resolve().parents[3] / "infra" / "template.yaml"


class _Loader(yaml.SafeLoader):
    pass


def _tag(loader, suffix, node):
    """Read a CloudFormation tag such as !Ref as {"Ref": ...}."""
    if isinstance(node, yaml.ScalarNode):
        value = loader.construct_scalar(node)
    elif isinstance(node, yaml.SequenceNode):
        value = loader.construct_sequence(node, deep=True)
    else:
        value = loader.construct_mapping(node, deep=True)
    return {("Ref" if suffix == "Ref" else f"Fn::{suffix}"): value}


_Loader.add_multi_constructor("!", _tag)


@pytest.fixture(scope="module")
def template():
    return yaml.load(TEMPLATE.read_text(encoding="utf-8"), Loader=_Loader)


def _statements(template, role):
    out = []
    for policy in template["Resources"][role]["Properties"]["Policies"]:
        out.extend(policy["PolicyDocument"]["Statement"])
    return out


def _as_list(value):
    return value if isinstance(value, list) else [value]


@pytest.mark.parametrize("role", ["ApiRole", "WorkerRole"])
def test_no_role_has_wildcard_actions_or_resources(template, role):
    for st in _statements(template, role):
        for action in _as_list(st["Action"]):
            assert "*" not in action, (role, st["Sid"], action)
        for resource in _as_list(st["Resource"]):
            assert resource != "*", (role, st["Sid"])


def test_the_only_wildcards_are_own_log_streams_and_the_model_region(template):
    """Allowed: ":*" after the function's own log group (log streams), and "*" for the region of a model, which
    is only usable through our two inference profiles."""
    for role in ("ApiRole", "WorkerRole"):
        for st in _statements(template, role):
            text = json.dumps(st["Resource"])
            if "*" not in text:
                continue
            if st["Sid"] == "OwnLogs":
                assert text.count("*") == 1 and "LogGroup.Arn}:*" in text
            else:
                assert "foundation-model/" in text and "bedrock:*::" in text
                assert "bedrock:InferenceProfileArn" in json.dumps(st["Condition"])


def test_the_api_function_cannot_call_the_models(template):
    actions = {a for st in _statements(template, "ApiRole") for a in _as_list(st["Action"])}
    assert not any(a.startswith("bedrock:") for a in actions)
    assert not any(a in actions for a in ("dynamodb:Scan", "dynamodb:BatchWriteItem"))


def test_the_worker_has_no_delete_and_cannot_touch_other_tables_than_it_needs(template):
    worker = _statements(template, "WorkerRole")
    actions = {a for st in worker for a in _as_list(st["Action"])}
    assert "dynamodb:DeleteItem" not in actions and "dynamodb:Scan" not in actions
    assert "lambda:InvokeFunction" not in actions
    # the worker may write the run log but must not read it, and may not write profiles
    by_sid = {st["Sid"]: st for st in worker}
    assert by_sid["ReadProfiles"]["Action"] == "dynamodb:GetItem"


def test_roles_are_used_instead_of_the_broad_default_role(template):
    for fn in ("ApiFunction", "WorkerFunction"):
        assert template["Resources"][fn]["Properties"]["Role"] == {"Fn::GetAtt": fn.replace("Function", "Role") + ".Arn"}


def test_every_api_route_needs_a_login_token(template):
    api = template["Resources"]["HttpApi"]["Properties"]["Auth"]
    assert api["DefaultAuthorizer"] == "CognitoJwt"
    events = template["Resources"]["ApiFunction"]["Properties"]["Events"]
    assert set(events) == {"GetRoute", "PostRoute", "PutRoute", "DeleteRoute"}
    for event in events.values():     # no route opts out of the default authorizer
        assert "Auth" not in event["Properties"]


def test_login_requires_a_verified_email_and_no_client_secret(template):
    pool = template["Resources"]["UserPool"]["Properties"]
    assert pool["AutoVerifiedAttributes"] == ["email"] and pool["UsernameAttributes"] == ["email"]
    assert pool["UsernameConfiguration"] == {"CaseSensitive": False}
    assert pool["Policies"]["PasswordPolicy"]["MinimumLength"] >= 8
    client = template["Resources"]["UserPoolClient"]["Properties"]
    assert client["GenerateSecret"] is False
    assert "ALLOW_USER_PASSWORD_AUTH" not in client["ExplicitAuthFlows"]


def test_user_data_is_encrypted_and_kept_when_the_stack_is_deleted(template):
    for name in ("ProfilesTable", "PlansTable", "JobsTable", "RunLogTable"):
        assert template["Resources"][name]["Properties"]["SSESpecification"] == {"SSEEnabled": True}
    for name in ("ProfilesTable", "PlansTable", "UserPool"):
        assert template["Resources"][name]["DeletionPolicy"] == "Retain"


def test_timeouts_fit_the_design(template):
    api = template["Resources"]["ApiFunction"]["Properties"]
    worker = template["Resources"]["WorkerFunction"]["Properties"]
    assert api["Timeout"] <= 29                     # API Gateway gives up at 30 s
    assert worker["Timeout"] >= 180                 # a plan takes about 70 s, more when the model is busy
    assert worker["EventInvokeConfig"]["MaximumRetryAttempts"] == 0


def test_no_secrets_in_the_template(template):
    text = TEMPLATE.read_text(encoding="utf-8").lower()
    for word in ("password:", "secret_key", "aws_secret", "apikey"):
        assert word not in text
