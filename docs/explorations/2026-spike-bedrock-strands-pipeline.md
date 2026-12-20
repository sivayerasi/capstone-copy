# Exploration: Strands + Bedrock three-agent pipeline

Date: 2026-12-08. Code: `backend/spike/` (throwaway).

## Hypothesis Card

| | Predicted | Actual |
|---|---|---|
| **Hypothesis** | A Strands pipeline on Bedrock (Sonnet planner, Haiku ingredient/recipe) can produce a valid, allergy-safe 7-day plan, shopping list and recipes in about 2 minutes | Speed met after grouping recipes. Allergy safety not met by the LLM alone |
| **Success signal** | Models respond in us-east-1; planner JSON passes schema; full run <= 2 min | Met: both models respond; JSON validated every run; full run 41 s |
| **Kill criteria** | Model access blocked; run > 5 min; cost too high | Not hit. First runs took 172 to 219 s |
| **Riskiest assumption** | Bedrock access and latency | Access works. Latency was limited by the account quota (10 Haiku requests per minute) |
| **Timebox** | 4 hours | Finished inside the timebox |

**Verdict**: Graduate with conditions. Group recipe calls, and enforce allergies with a code validator.

## What Was Built
A script that runs Meal Planner (Sonnet 4.5), Ingredient agent (Haiku 4.5) and Recipe agent (Haiku 4.5, parallel) for one sample family: 4 people, vegetarian, South Indian, one nut-allergic member, INR 4000 budget.

## Evidence
- Run 1 (24 single-dish recipe calls, 8 parallel): 219 s. Run 2 (24 parallel): 172 s. Most recipes took 5 s, the rest waited 20 to 140 s.
- Account quota: 10 cross-region requests per minute for Haiku 4.5. A plan needed about 25 Haiku calls. The link between quota and slowness is inferred from the numbers. No throttling error was inspected.
- Run 3 (recipes grouped 4 per call, 5 calls): 41 s total. Planner 21 s, ingredient 10 s, recipes 10 s. About 8k input and 11k output tokens.
- Run 3 output: Day 4 lunch "Tamarind Rice with Brinjal Curry and Curd" listed peanuts, and the shopping list included Peanuts. The family has a nut-allergic member.

## What Worked
- Strands with Bedrock, structured JSON output validated against pydantic schemas.
- Grouped recipe calls stay under the request limit.

## What Didn't Work
- The planner violated a declared allergy.
- The spike generated recipes without the shopping list, so quantities could differ (FR-REC-03).
- AI-estimated prices, not the price reference table.

## Surprises
- The nut allergy was violated by an ordinary ingredient (peanuts), not a hidden one.
- The plan and cost vary between runs (INR 3170 to 4585 across runs).

## Carry Forward
**Validated patterns:** code-based orchestration; grouped recipe calls; structured output per agent.
**Discovered constraints:** 10 requests per minute per model; the limit is shared across the account.
**Risks identified:** LLM allergy errors; quota exhaustion with several concurrent users; SSO session expiry during long work.
**Open questions:** compare newer Sonnet/Haiku versions; whether to request a quota increase; accuracy with more families (this was 3 runs of 1 family).

## Decision
Graduate. Records: docs/decisions/0001 to 0006.
