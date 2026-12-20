# ADR-0011: Cost estimate and budget alert

**Date**: 2026-12-08 (updated 2026-12-16 with end-to-end measurements, Task 16)
**Status**: Accepted (measured on the built pipeline)
**Deciders**: Siva Mohan Yerasi
**Category**: Cost
**Reversibility**: High

## Context
The scope requires AWS cost to stay within budget or credits (NFR-CST-02). The AWS Pricing Calculator was not used. The first estimate came from a spike (USD 0.10 per plan, then doubled as a guess). After the pipeline was built, plans were measured on 8 different families (9 full-plan runs) with the real prompts, safety fixes and recipes. Full data: `docs/test-results/end-to-end-measurement.md`. A separate cost note (`cost-per-user.md`) was reviewed and **not used**, because it describes a different design (about 28 calls per plan, Mumbai).

## Terms used
- **Exchange rate:** AWS bills in US dollars. We use INR 95 per USD.
- **Tax and fees:** +20% for 18% GST and card fees, applied to all INR figures.

## Decision
Plan on the measured cost, with about 20% headroom.
- **Measured:** USD 0.169 per plan on average (range 0.142 to 0.199), 9 to 11 model calls, 64 to 83 seconds. A swap costs USD 0.023.
- **Planning figure:** USD 0.20 per plan (the highest measured run, 0.199). It also covers the possible 10% regional price difference and extra safety fixes.

Set an AWS budget alert at USD 25 per month.

## Cost per plan (measured, 9 runs)
| Item | Value |
|---|---|
| Model calls per plan | 9 to 11 |
| Cost per plan | USD 0.142 to 0.199, mean 0.169 |
| Time per plan | 64 to 83 s (target 120 s) |
| Swap one meal | USD 0.023, 9 s |
| Regenerate one day | USD 0.039, 19 s |
| Regenerate all unlocked meals | USD 0.155, 56 s |

Prices used: Sonnet USD 3 in / 15 out per million tokens (confirmed on the Anthropic docs and several Bedrock price pages, Dec 2026; some regional endpoints list about 10% more). Haiku USD 1 / 5 per million (2026 pricing article).

## Cost per user and total per month
Assumes 4 plans and 8 meal swaps per user per month. INR includes exchange rate and tax.
| | Measured (USD 0.86 per user) | Planning figure |
|---|---:|---:|
| 1 user | ~INR 98 | ~INR 120 |
| 10 users | ~INR 980 | ~INR 1,200 |
| 100 users | ~INR 9,800 | ~INR 12,000 |

Other AWS services add about USD 2 to 3 for 100 users and mostly fall inside the free tier. The AI model is about 95% of the cost.

## Capstone demo (with tax)
| Test plans | Measured | Planning figure |
|---:|---:|---:|
| 50 | ~INR 960 | ~INR 1,100 |
| 200 | ~INR 3,900 | ~INR 4,600 |

## Options Considered
### Option 1: Sonnet planner, Haiku for the rest (ADR-0004), grouped recipes (ADR-0006)
- Pros: fewer calls and tokens; 41 s per plan in the spike
- Cons: production cost is unmeasured
### Option 2: One recipe call per dish
- Pros: simpler code
- Cons: about 28 calls per plan, higher cost, slower under the request limit

## Consequences
### Positive
- The figure comes from real runs of the built pipeline, not a guess.
### Negative
- Only 9 runs on 8 families; real users may ask for harder plans (more unsafe first answers, more fixes).
- At USD 0.169 per plan, the USD 25 alert is reached after about 148 plans (swaps add to this).
- The request limit (10 per minute per model, shared by the account) may need a quota increase for many users.
### Follow-up Actions
- [ ] Create an AWS budget alert (USD 25 per month) (Siva; planned in Task 30)
- [x] Confirm current Bedrock prices (Sonnet USD 3 / 15 confirmed 2026-12-16; exchange rate still an assumption)
- [x] Log tokens per agent per run in the RunLog (ADR-0008) (Task 14)
- [x] Measure with production prompts, retries, swaps and day regeneration; replace the 2x allowance with the measured number (Task 16)

## Review Trigger
Measured cost per plan above USD 0.20, a month above the alert, or a model change (ADR-0004).

---
## Plain-Language Summary
**What we decided**: Plan on about INR 100 per user per month (measured), and use INR 120 as the safe figure.
**What this means for the product**: 100 users cost about INR 9,800 to 12,000 per month. The demo costs about INR 960 to 4,600.
**What this costs**: Almost all of it is AI model use.
**What we're giving up**: Some certainty, because only 9 test runs were measured.
**What would trigger a change**: A cost per plan above USD 0.20, a model change, or a bill above the alert.
