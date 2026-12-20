# ADR-0008: Database: DynamoDB with four tables

**Date**: 2026-12-08
**Status**: Accepted
**Deciders**: Siva Mohan Yerasi
**Category**: Data
**Reversibility**: Medium (data access is kept in one module, `services/database.py`)

## Context
Stored data: family profiles, saved plans (meals, shopping list, recipes), generation job status (ADR-0007), and a trace of each run (NFR-REL-03: log each agent's input, output and validation result). Users and passwords are held by Cognito. One plan was about 50 KB in the spike. Each user sees only their own data (FR-ACC-04). One developer, December deadline.

## Decision
Use Amazon DynamoDB with four tables:
| Table | Holds | Key |
|---|---|---|
| Profiles | Members, allergies, diet, region, weekly budget | user ID + profile ID |
| Plans | One saved plan as one item: meals with locked flags, shopping list, recipes, copy of the profile used | user ID + plan ID |
| Jobs | Generation status (waiting, running, done, failed) and result reference | job ID, with automatic expiry |
| RunLog | One item per agent message in a run: agent name, input, output, validator result, retry number, token counts, time | job ID + message sequence number, with automatic expiry (proposed 90 days) |

RunLog rules: each message is its own item, to stay under the 400 KB item limit. Do not store email addresses or secrets (NFR-SEC-06, NFR-SEC-03). The log can contain allergy details, so it has the same encryption and per-user access as Profiles. Token counts per agent also feed the cost tracking in ADR-0011.

No Users table. Cognito owns accounts, and the app stores only the Cognito user ID.

## Options Considered
### Option 1: DynamoDB, three tables
- Pros: already in scope; no servers; low cost; encrypted at rest by default; user-ID keys isolate data; automatic expiry for jobs
- Cons: awkward for queries across all users
### Option 2: Aurora PostgreSQL (relational)
- Pros: natural for linked data; flexible queries
- Cons: higher cost; more setup; needs a private network for Lambda

## Consequences
### Positive
- The trace shows what each agent received and returned and whether the validator passed it. This helps debugging, testing and the report.
- Plan open, save and delete are single operations (FR-DAT-02, FR-DAT-03, FR-WEB-07).
- The profile copy inside each plan covers FR-DAT-04.
### Negative
- Cross-user reporting is hard. This is not a v1 need.
- A run adds about 20 to 30 small log writes. Cost is tiny but not measured.
- Plan items must stay under 400 KB. A typical plan uses about 50 KB.
### Follow-up Actions
- [ ] Decide the log retention period and what to redact from logged inputs (Siva)
- [x] Define exact fields and the access patterns in the build (Task 17: `services/database.py`; bodies stored as JSON text, user ID on every call, Jobs and RunLog items carry the owner's user ID)
- [ ] Turn on encryption and point-in-time recovery; give the Lambda role access to only these tables (Siva)

## Review Trigger
Need for cross-user queries, or plans approach the item size limit. Needs not known now will be handled when they appear.

---
## Plain-Language Summary
**What we decided**: Store everything in DynamoDB, in four tables: profiles, plans, jobs and a run log.
**What this means for the product**: Each run keeps a record of what every agent did, which helps fix mistakes. Saved plans come back after login, and each user sees only their own.
**What this costs**: Very little at this size.
**What we're giving up**: Easy cross-user reporting.
**What would trigger a change**: That kind of reporting need, or very large plans.
