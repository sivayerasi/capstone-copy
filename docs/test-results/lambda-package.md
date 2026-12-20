# Lambda package and local run (Task 19)

Date: 2026-12-17. Tested with `sam build` and `sam local invoke` (Docker, Lambda Python 3.13 arm64 image). Not deployed.

## Package size
| Item | Measured | Lambda limit |
|---|---|---|
| Unzipped, per function | 74 MB | 250 MB |
| Zipped, per function | 30.3 MB | 50 MB for direct upload |

Largest parts: botocore 27 MB, cryptography 14 MB, strands 5 MB, pydantic_core 5 MB. The API and worker functions use the same package.

## Start-up (cold start)
- Importing the worker (Strands, pydantic, boto3, our code) takes about 0.5 s in the Lambda image on this computer (5 runs: 0.48 to 0.51 s).
- `sam local` reports an Init Duration of 0.03 ms. That value is not real, so it is not used.
- **Not measured:** a real cold start on AWS. A Lambda with 1024 MB has less CPU than this computer, so the import may take about 1 to 2 s there. Measure it after the first deploy (look for "Init Duration" in the CloudWatch REPORT line).
- Effect on the user: the plan takes about 70 s, so even a 3 s cold start stays far below the 120 s target.

## Worker run in the Lambda container
Command: `sam local invoke WorkerFunction` with a local DynamoDB (Docker) and real Bedrock models.
| Result | Value |
|---|---|
| Job status | waiting, running (starting, planning, ingredients, recipes), done |
| Time | 67 s |
| Model calls / cost | 9 calls, USD 0.162 |
| Saved plan | 28 meals, 26 recipes, shopping list Rs 1,615, complete |
| Run log | 20 items, summary status "complete" |
| Memory | 1024 MB used of 1024 MB reported by SAM local (SAM local shows the limit, not the real peak) |

Memory use must be checked after the first deploy (CloudWatch "Max Memory Used").

## How to repeat
```
docker run -d --name nutrition-ddb -p 8000:8000 amazon/dynamodb-local -jar DynamoDBLocal.jar -sharedDb
python scripts/local_worker_check.py setup
cd infra && sam build && sam local invoke WorkerFunction -e .local/worker-event.json \
  --parameter-overrides DynamoDbEndpoint=http://host.docker.internal:8000 --profile infinitra-build --region us-east-1
python scripts/local_worker_check.py verify
docker rm -f nutrition-ddb
```
Needs an AWS login (`aws sso login --profile infinitra-build`). Each run costs about USD 0.17.

## Problems found and fixed
- `sam local` cannot read an `Fn::If` in the template, so the local database address is a plain setting, empty when deployed.
- DynamoDB Local keeps separate data per access key unless started with `-sharedDb`.
- The worker now logs the full error to the function log when a job cannot start (the user still sees only a short message).
