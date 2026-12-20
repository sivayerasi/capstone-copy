# ADR-0005: Orchestration: code-based pipeline

**Date**: 2026-12-08
**Status**: Accepted
**Deciders**: Siva Mohan Yerasi
**Category**: Architecture
**Reversibility**: Medium

## Context
The flow is always Meal Planner, Ingredient, Recipe. Safety checks, retries, locked meals and partial regeneration must be exact.

## Decision
Plain Python (`orchestrator/pipeline.py`) controls the order, validator calls, retries and what re-runs. Each agent is still a Strands agent.

## Options Considered
### Option 1: Code-based pipeline
- Pros: validator cannot be skipped; locked meals stay unchanged; parallel calls under our control; repeatable tests
- Cons: not an "autonomous" system
### Option 2: An LLM orchestrator agent
- Pros: flexible for open-ended tasks
- Cons: extra slow and costly calls; may skip checks or change locked meals

## Consequences
### Positive
- Meets FR-SAF-04, FR-EDT-05, FR-EDT-07 and NFR-CST-03 by construction.
### Negative
- Describe it in the report as a multi-agent system with deterministic orchestration.
### Follow-up Actions
- [ ] Optional later: an LLM step to read free-text swap requests, inside the pipeline (Siva)

## Review Trigger
A requirement appears that needs dynamic routing.

---
## Plain-Language Summary
**What we decided**: Code is the boss of the three AI agents.
**What this means for the product**: Safety checks always run and edits are exact.
**What this costs**: Nothing extra.
**What we're giving up**: A more autonomous demo.
**What would trigger a change**: A need for flexible routing.
