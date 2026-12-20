# ADR-0006: Pipeline design from the spike

**Date**: 2026-12-08
**Status**: Accepted
**Deciders**: Siva Mohan Yerasi
**Category**: Architecture
**Reversibility**: Medium
**Evidence**: docs/explorations/2026-spike-bedrock-strands-pipeline.md

## Context
The spike found three problems: the account limit of 10 Haiku requests per minute made 25 calls slow (172 to 219 s); the planner included peanuts for a nut-allergic family; and recipes did not use the shopping list quantities.

## Decision
1. **Grouped recipe calls:** about 4 dishes per call. Cuts Haiku calls from about 25 to about 6 (run time 41 s).
2. **Quantities flow:** Meal Planner, then Ingredient agent gives quantities per dish for the family size, then code adds them into the weekly shopping list, then the Recipe agent writes recipes from the same per-dish quantities.
3. **Prices from code:** a shopping list builder prices items from `data/price_reference.json` and compares the total with the budget. The AI does not estimate prices.
4. **Code validator after every agent:** Meal Planner, Ingredient and Recipe output are all checked against allergies and diet. On a conflict: ask the agent to fix it, up to 2 tries, then drop the dish and tell the user. The allergen list covers hidden sources (peanut under nuts; ghee and paneer under dairy; maida under gluten).

## Options Considered
### Option 1: This design
- Pros: fast; under the request limit; consistent quantities; safe by rule
- Cons: more code than letting the AI do everything
### Option 2: One recipe call per dish, request a quota increase
- Pros: simpler code
- Cons: depends on AWS approving the increase; still shared across users
### Option 3: Trust the model on allergies, with prompts only
- Pros: least code
- Cons: failed in the spike; unacceptable for a safety requirement

## Consequences
### Positive
- Supports FR-SAF-01 to 06, FR-REC-03, FR-ING-05, NFR-PER-01.
### Negative
- A grouped call that fails affects 4 dishes; retry per group.
- The allergen list and price table need building and upkeep.
### Follow-up Actions
- [ ] Fill allergen_lexicon.json and price_reference.json (Siva)
- [ ] Test with several families, including vegan, and check allergy results (Siva)
- [ ] Build real code in backend/src/project_nutrition (Siva)

## Review Trigger
More concurrent users, a quota change, or any allergy conflict in testing.

---
## Plain-Language Summary
**What we decided**: Fewer, grouped AI calls; a code check after every agent; code, not AI, adds up and prices the shopping list.
**What this means for the product**: Plans in under a minute, and unsafe dishes are caught.
**What this costs**: More code to write.
**What we're giving up**: Some simplicity.
**What would trigger a change**: Any allergy conflict slipping through, or quota changes.
