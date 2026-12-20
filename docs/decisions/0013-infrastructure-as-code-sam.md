# ADR-0013: Infrastructure as code: AWS SAM

**Date**: 2026-12-08
**Status**: Accepted
**Deciders**: Siva Mohan Yerasi
**Category**: Infrastructure
**Reversibility**: High (SAM produces CloudFormation, so a move to CDK is possible)

## Context
Infrastructure to define: API Gateway, Lambda functions (API and worker), four DynamoDB tables (ADR-0008), Cognito (ADR-0009), S3 with CloudFront (ADR-0010), IAM roles, a budget alert, and Secrets Manager. One developer, December deadline. `infra/` is empty.

## Decision
Use AWS SAM, in `infra/template.yaml`. Resources SAM has no shortcut for (Cognito, CloudFront, S3, budget alert) are written as plain CloudFormation in the same file.

## Options Considered
### Option 1: AWS SAM
- Pros: short syntax for Lambda, API Gateway and DynamoDB; `sam local` runs Lambdas on the developer machine; no extra concepts beyond YAML
- Cons: YAML gets long for CloudFront and Cognito; no code-level helpers for permissions
### Option 2: AWS CDK (Python)
- Pros: short code; helpers that give least-privilege permissions (NFR-SEC-02)
- Cons: needs a one-time bootstrap in the AWS account; extra concepts to learn; no local Lambda testing built in
### Option 3: Plain CloudFormation
- Pros: no extra tool
- Cons: the longest to write

## Consequences
### Positive
- Fast to start and fits a Lambda-centred design.
- Every deploy is repeatable from `infra/`.
### Negative
- CloudFront and Cognito YAML needs care.
- Least-privilege IAM policies are written by hand and need review.
### Follow-up Actions
- [ ] Create `infra/template.yaml` with the API, worker Lambda, tables and Cognito (Siva)
- [ ] Use the `infra/` template for the budget alert (ADR-0011) (Siva)
- [ ] Every real `sam deploy` must pass the live-account confirmation check (resolve the account with `aws sts get-caller-identity`, compare to the recorded target, then confirm) (Siva)
- [ ] Decide CI/CD (GitHub Actions was proposed in the comparison note; not decided) (Siva)
- [ ] Record the target account in `.compass/context.json` under `deployment.cloud_account_map` before the first deploy (Siva)

## Review Trigger
The YAML becomes hard to manage, or a feature needs CDK-only constructs.

---
## Plain-Language Summary
**What we decided**: Describe the AWS setup in one SAM file, and deploy from it.
**What this means for the product**: The setup is repeatable and can be rebuilt from the repo.
**What this costs**: Nothing. The AWS resources it creates have their own cost.
**What we're giving up**: CDK's code helpers.
**What would trigger a change**: The file becoming too hard to manage.
