# ADR-0002: LLM: Amazon Bedrock in us-east-1

**Date**: 2026-12-08
**Status**: Accepted
**Deciders**: Siva Mohan Yerasi
**Category**: Technology
**Reversibility**: Medium

## Context
Scope requires AWS only. The spike tested the account `705229834629` with the `infinitra-build` SSO profile.

## Decision
Use Amazon Bedrock, region us-east-1, with Claude models.

## Options Considered
### Option 1: Amazon Bedrock
- Pros: AWS-only; IAM access with no API keys; both models responded in the spike
- Cons: request quotas: 10 per minute for each of Sonnet 4.5 and Haiku 4.5 (cross-region)
### Option 2: Other LLM providers
- Pros: possibly free tiers
- Cons: breaks the AWS-only constraint; needs API keys

## Consequences
### Positive
- No keys in code (NFR-SEC-02, NFR-SEC-03).
### Negative
- The quota limits concurrent users. One plan uses about 6 Haiku calls and 1 Sonnet call.
### Follow-up Actions
- [ ] Ask AWS for a higher quota if more than a few users are expected (Siva)
- [ ] Set an AWS budget alert (NFR-CST-02) (Siva)
- [ ] Use a least-privilege role for the app, not AdministratorAccess (Siva)

## Review Trigger
Quota blocks the demo, or costs exceed credits.

---
## Plain-Language Summary
**What we decided**: Use Bedrock for the AI models.
**What this means for the product**: Plans generate inside AWS with no passwords in code.
**What this costs**: About 8k input and 11k output tokens per plan in the spike (final cost still to be calculated).
**What we're giving up**: Freedom to use other AI providers.
**What would trigger a change**: Limits or costs that we cannot fix.
