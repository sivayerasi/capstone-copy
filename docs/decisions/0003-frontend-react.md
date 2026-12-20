# ADR-0003: Frontend: React

**Date**: 2026-12-08
**Status**: Accepted
**Deciders**: Siva Mohan Yerasi
**Category**: Technology
**Reversibility**: Low (hard to change after the UI is built)

## Context
The UI needs login, profile form, 7x4 plan view, shopping list, recipes, saved plans, and mobile support (FR-WEB-01 to 11). `frontend/src` already has page files (.jsx).

## Decision
Use React, hosted on AWS Amplify or S3 with CloudFront (hosting still open).

## Options Considered
### Option 1: React
- Pros: matches the existing page files; rich ecosystem
- Cons: more setup than plain HTML
### Option 2: Plain HTML and JavaScript
- Pros: simplest
- Cons: harder to manage many views and state

## Consequences
### Positive
- Component structure suits the plan, list and recipe views.
### Negative
- Extra build tooling to learn and maintain.
### Follow-up Actions
- [ ] Choose hosting: Amplify or S3 with CloudFront (Siva)

## Review Trigger
UI work falls behind schedule.

---
## Plain-Language Summary
**What we decided**: Build the website with React.
**What this means for the product**: Works on desktop and mobile.
**What this costs**: Learning time.
**What we're giving up**: Simplicity of plain pages.
**What would trigger a change**: Falling behind schedule.
