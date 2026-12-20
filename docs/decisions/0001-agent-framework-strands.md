# ADR-0001: Agent framework: Strands Agents

**Date**: 2026-12-08
**Status**: Accepted
**Deciders**: Siva Mohan Yerasi
**Category**: Architecture
**Reversibility**: Medium (agent code is small; prompts and schemas are reusable)

## Context
Three agents (Meal Planner, Ingredient, Recipe) must return structured JSON. All services are from AWS.

## Decision
Use the Strands Agents SDK (Python).

## Options Considered
### Option 1: Strands Agents
- Pros: AWS-supported; Bedrock model support built in; structured output with pydantic worked in the spike
- Cons: newer ecosystem, smaller community
### Option 2: Amazon Bedrock Agents
- Pros: fully managed
- Cons: less control over retries, validation and parallel calls; harder to test locally
### Option 3: CrewAI or LangGraph
- Pros: large communities
- Cons: not AWS-native; extra dependency with no clear gain

## Consequences
### Positive
- Spike ran end to end with validated JSON.
### Negative
- Library version 1.69.0 may change; pin the version.
### Follow-up Actions
- [ ] Pin the strands-agents version in backend/requirements.txt (Siva)

## Review Trigger
Strands cannot meet a requirement, such as parallel calls or schema output.

---
## Plain-Language Summary
**What we decided**: Use Strands to build the three agents.
**What this means for the product**: The agents are Python code we control.
**What this costs**: Nothing extra. It is open source.
**What we're giving up**: A fully managed service.
**What would trigger a change**: Strands blocks a needed feature.
