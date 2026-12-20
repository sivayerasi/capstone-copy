# ADR-0004: Model per agent: Sonnet for planning, Haiku for the rest

**Date**: 2026-12-08
**Status**: Accepted (final versions confirmed by testing, per NFR-CST-01)
**Deciders**: Siva Mohan Yerasi
**Category**: Technology
**Reversibility**: High (model ID is a setting in .env)

## Context
Planning is the hardest step and the one where allergy rules matter most. The other two are more routine.

## Decision
- Meal Planner: Claude Sonnet (tested: 4.5, about 20 s per plan)
- Ingredient and Recipe agents: Claude Haiku (tested: 4.5; ingredient 10 s, grouped recipes 10 s)

## Options Considered
### Option 1: Sonnet planner, Haiku others
- Pros: stronger model where reasoning matters; faster and cheaper elsewhere
- Cons: two quotas to manage
### Option 2: Sonnet for all
- Pros: simpler
- Cons: slower and costlier; same 10 per minute limit

## Consequences
### Positive
- Fast: full run 41 s.
### Negative
- Sonnet still broke the allergy rule once. A model choice does not replace the validator (ADR-0006).
### Follow-up Actions
- [ ] Compare newer Sonnet and Haiku versions (also available in the account) on speed, cost and allergy errors (Siva). **Skipped in Task 16 (2026-12-16) to save cost.** The measured pipeline already meets the 120 s target (64 to 83 s) and the cost target, so this is optional.
- [ ] Set BEDROCK_MODEL_PLANNER and BEDROCK_MODEL_FAST in .env (Siva)

## Review Trigger
A newer model is clearly better, or a model is retired.

---
## Plain-Language Summary
**What we decided**: A stronger AI plans, and a faster AI does lists and recipes.
**What this means for the product**: Plans in under a minute.
**What this costs**: Small per plan; exact figure still to calculate.
**What we're giving up**: The simplicity of a single model.
**What would trigger a change**: A better model, or poor test results.
