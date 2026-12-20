# ADR-0010: Frontend hosting: S3 with CloudFront

**Date**: 2026-12-08
**Status**: Accepted
**Deciders**: Siva Mohan Yerasi
**Category**: Infrastructure
**Reversibility**: High (static files can move to another host)

## Context
The React app (ADR-0003) is a static site. It needs HTTPS (NFR-SEC-01) and must work on desktop and mobile. AWS pricing sources suggest both options below cost very little at this size. Amplify's plans changed recently, and I did not test either in the account.

## Decision
Host the built React files in a private S3 bucket, served through CloudFront with HTTPS. CloudFront reads the bucket through origin access control, so the bucket is not public.

## Options Considered
### Option 1: S3 with CloudFront
- Pros: very low cost (about 0.50 USD per month for a small site, per AWS FAQ); full control; no extra pricing plans
- Cons: more setup; each release means upload files and clear the CloudFront cache
### Option 2: AWS Amplify Hosting
- Pros: deploys from git; less setup
- Cons: plans and pricing changed recently; extra service to learn

## Consequences
### Positive
- Few moving parts and a predictable bill.
### Negative
- We write the infrastructure definition and a deploy script ourselves.
- React routes need CloudFront to return index.html for unknown paths.
### Follow-up Actions
- [ ] Define the bucket and CloudFront in infra/ (Siva)
- [ ] Add a deploy script in scripts/ that uploads files and clears the cache (Siva)
- [ ] Any real deploy goes through the live-account confirmation check first (Siva)

## Review Trigger
Deploys become a time sink, or hosting cost rises.

---
## Plain-Language Summary
**What we decided**: Store the website files in S3 and serve them through CloudFront.
**What this means for the product**: A secure web address that works on phones and desktops.
**What this costs**: Cents per month.
**What we're giving up**: Amplify's automatic deploys from git.
**What would trigger a change**: Deploys taking too much time.
