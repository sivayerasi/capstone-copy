# Project Nutrition: Architecture

**Date**: 2026-12-08
**Status**: Draft, based on decision records 0001 to 0013
**Region**: us-east-1

## 1. Overview
A user logs in, enters a family profile, and starts a plan. A background job runs three AI agents in order. A code validator checks every agent's output. The user sees a 7-day plan, a shopping list and recipes.

## 2. Diagram
```
                    User's browser (desktop / mobile)
                               |
                 +-------------+--------------+
                 |                            |
     CloudFront + S3                   Amazon Cognito
     (React website)                (sign-up, login, token)
                                              |
                               token sent with every request
                                              |
                                      API Gateway
                                  (checks the token)
                                              |
                 +----------------------------+------------------+
                 |                                               |
         API Lambda (Python)                    Worker Lambda (Python, long run)
         profiles, plans, job status            Code-based pipeline:
                 |                               1. Meal Planner (Sonnet)
                 |                               2. Validator
                 |                               3. Ingredient agent (Haiku)
                 |                               4. Validator
                 |                               5. Shopping list builder (code + price table)
                 |                               6. Recipe agent (Haiku, 4 dishes per call)
                 |                               7. Validator
                 |                                               |
                 |                                       Amazon Bedrock
                 |                                (Claude Sonnet and Haiku)
                 |                                               |
                 +-----------------------+-----------------------+
                                         |
                                     DynamoDB
                           Profiles | Plans | Jobs | RunLog
```
Also: Secrets Manager, CloudWatch logs, AWS budget alert, IAM roles with least privilege.

## 3. Stack
| Layer | Choice | Record |
|---|---|---|
| Frontend | React, hosted on S3 with CloudFront | 0003, 0010 |
| Login | Cognito, email code at sign-up | 0009 |
| API | API Gateway and Lambda (Python) | 0007 |
| Agents | Strands, three agents | 0001 |
| Orchestration | Plain Python pipeline, validator after each agent | 0005, 0006 |
| Models | Sonnet for planning, Haiku for ingredients and recipes | 0004 |
| LLM service | Amazon Bedrock | 0002 |
| Database | DynamoDB, four tables | 0008 |
| Region | us-east-1 | 0012 |
| Infrastructure | AWS SAM (`infra/template.yaml`) | 0013 |
| Cost | About INR 60 per user per month measured, about INR 120 planning figure | 0011 |

## 4. Flow for one plan
1. The user clicks generate. The API Lambda creates a job and returns its job ID.
2. The worker Lambda runs the pipeline.
3. After each agent, the validator checks allergies and diet. On a conflict it asks the agent to fix it, up to 2 tries, then drops the dish and tells the user.
4. The shopping list builder adds the per-dish quantities and prices them from `price_reference.json`. It warns if the total is over the budget.
5. The worker saves the plan to DynamoDB and writes each agent message to the RunLog.
6. The browser checks the job status until the plan is ready.

## 5. Data (DynamoDB)
| Table | Holds |
|---|---|
| Profiles | Family members, allergies, diet, region, budget |
| Plans | Saved plan: meals with locked flags, shopping list, recipes, copy of the profile used |
| Jobs | Generation status, with automatic expiry |
| RunLog | One item per agent message: input, output, validator result, retries, tokens, with automatic expiry |

## 6. Security
- HTTPS everywhere. Cognito token checked at API Gateway. The user ID comes from the verified token.
- Each user reads only their own data (keys start with the user ID).
- IAM roles with least privilege. No keys in code. Secrets in Secrets Manager.
- Data encrypted at rest. Emails are not sent to the model. The RunLog holds no emails or secrets.
- Allergy safety is enforced by the code validator and does not rely on the model.

## 7. Spike findings that shaped this design
- Grouping recipes (4 dishes per call) cut a run from 172 to 219 s to about 41 s, under the 10-requests-per-minute Haiku limit.
- The planner included peanuts for a nut-allergic family in 3 of the 4 spike runs where the output was checked for peanuts, so the validator is required.

## 8. Open items
- CI/CD (for example GitHub Actions): not decided.
- Whether data must stay in India: ask the reviewer (ADR-0012).
- Cost: replace the estimate with measured numbers after the build (ADR-0011).
- Account and role: the spike used an administrator role in account `705229834629`. The app needs a least-privilege role, and the target account must be recorded before any deploy.
- Lambda cold starts and package size with Strands: not tested.
