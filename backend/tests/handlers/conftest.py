import boto3
import pytest
from moto import mock_aws

from project_nutrition.services.database import Database
from tests.services.test_database import NAMES, _template_tables


@pytest.fixture
def db():
    """A fake DynamoDB with the four tables from infra/template.yaml."""
    with mock_aws():
        resource = boto3.resource("dynamodb", region_name="us-east-1")
        wanted = {"ProfilesTable": "Profiles", "PlansTable": "Plans", "JobsTable": "Jobs", "RunLogTable": "RunLog"}
        for logical, props in _template_tables().items():
            resource.create_table(TableName=wanted[logical], BillingMode="PAY_PER_REQUEST",
                                  AttributeDefinitions=props["AttributeDefinitions"], KeySchema=props["KeySchema"])
        yield Database(NAMES, resource=resource)
