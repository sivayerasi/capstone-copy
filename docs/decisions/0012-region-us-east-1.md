# ADR-0012: Region: us-east-1

**Date**: 2026-12-08
**Status**: Accepted
**Deciders**: Siva Mohan Yerasi
**Category**: Infrastructure
**Reversibility**: Medium (resources can be recreated in another region; stored data must be migrated)

## Context
The requirements already name us-east-1 (SRS 2.3, scope section 5). The spike ran only there, using the account `705229834629`. A comparison tech stack note chose Mumbai (`ap-south-1`) to keep data in India. Our scope and requirements do not state a data-residency rule.

## Decision
Run everything in **us-east-1**: Bedrock, Lambda, API Gateway, DynamoDB, Cognito, S3 and CloudFront.

## Options Considered
### Option 1: us-east-1
- Pros: matches the requirements; both models tested here; no change to the spike results; usually the first region to get new AWS features
- Cons: user data (allergies, family details) is stored in the US; farther from users in India (small delay on each request)
### Option 2: Mumbai (ap-south-1) with the India Bedrock profile
- Pros: data stays in India; closer to users
- Cons: not tested in this account; model availability, quotas and prices unchecked (the comparison note lists Haiku at $1.10 / $5.50 per million tokens, about 10% higher); only Haiku is named in that note, so a Sonnet planner may not be available

## Consequences
### Positive
- No retest of the pipeline. Speed (41 s) and the 10 requests-per-minute limit were measured here.
### Negative
- If a data-residency rule appears (for example from the capstone review), the data must move to India.
- The "not medical advice" disclaimer and a short privacy note should say where data is stored.
- The cost ceiling in ADR-0011 uses Mumbai prices. In us-east-1 it would be slightly lower.
### Follow-up Actions
- [ ] Ask the reviewer whether data must stay in India (Siva)
- [ ] State the storage location in the privacy note (Siva)
- [ ] Keep the region in one setting (AWS_REGION in .env) so a move is a configuration change (Siva)

## Review Trigger
Any rule that data must stay in India, or a quota or model problem in us-east-1.

---
## Plain-Language Summary
**What we decided**: Run the whole app in the AWS region us-east-1.
**What this means for the product**: Everything we tested keeps working. Family data is stored in the US.
**What this costs**: Same as the estimate, or slightly less.
**What we're giving up**: Keeping data in India, and a bit of speed for Indian users.
**What would trigger a change**: A rule that data stays in India.
