# ADR-0007: Compute: AWS Lambda with an async job

**Date**: 2026-12-08
**Status**: Accepted
**Deciders**: Siva Mohan Yerasi
**Category**: Architecture
**Reversibility**: High (the pipeline is plain Python and can move to another host)

## Context
One plan takes about 41 s in the spike. API Gateway cuts a request off after 29 s, so the browser cannot wait for the result in one request (NFR-PER-03). The scope already proposes API Gateway with Lambda.

## Decision
Run the pipeline in AWS Lambda (Python). The API starts a generation job and returns a job ID. The pipeline runs in the background and writes its status and result to DynamoDB. The browser checks the status until the plan is ready.

## Options Considered
### Option 1: Lambda with an async job
- Pros: already in scope; very low cost; Lambda allows up to 15 minutes; no new service to learn
- Cons: needs a job-status design; 15-minute limit
### Option 2: Amazon Bedrock AgentCore Runtime
- Pros: built for agents; sessions up to 8 hours; supports Strands
- Cons: new service and deploy flow for a solo developer; cost for this use not compared; not needed for a 41 s run

## Consequences
### Positive
- Fewer new services before the December deadline.
### Negative
- We build the job-status flow ourselves.
- Not tested: Lambda cold starts and package size with Strands.
### Follow-up Actions
- [x] Design the job record (job ID, status, result location) in DynamoDB (Task 17)
- [x] Test the pipeline inside Lambda early in the build (Task 19: local Lambda container, 67 s, package 74 MB; real AWS cold start still to measure after deploy)

## Review Trigger
Runs approach the 15-minute limit, or AgentCore features become needed.

---
## Plain-Language Summary
**What we decided**: Run the agents in AWS Lambda. The user starts a plan and the page keeps checking until it is ready.
**What this means for the product**: A progress indicator while the plan is built.
**What this costs**: Very little.
**What we're giving up**: AgentCore's built-in agent features.
**What would trigger a change**: Much longer runs, or a need for AgentCore features.
