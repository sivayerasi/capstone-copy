# ADR-0009: Login: Amazon Cognito with email verification

**Date**: 2026-12-08
**Status**: Accepted
**Deciders**: Siva Mohan Yerasi
**Category**: Security
**Reversibility**: Medium (changing providers later means migrating users)

## Context
Requirements: sign up, log in and log out with email and password; hashed passwords; reject duplicate emails; each user sees only their own data (FR-ACC-01 to 05). Social login and password-reset email are out of scope for v1.

## Decision
Use an Amazon Cognito user pool with email sign-in.
1. The React pages call Cognito for sign-up, login and logout.
2. New users confirm their email with a code sent by Cognito (built-in email sender).
3. API Gateway checks the Cognito token on every API request and blocks requests without a valid token.
4. Lambda takes the user ID from the verified token and uses it as the DynamoDB key (ADR-0008). The app never trusts a user ID sent by the browser.

## Options Considered
### Option 1: Cognito with email verification
- Pros: in scope; no password code to write; duplicate emails rejected; free at this scale; blocks fake emails
- Cons: built-in email sender has a daily limit; the sign-up flow has an extra step
### Option 2: Cognito without verification
- Pros: fastest to build and demo
- Cons: anyone can register a made-up email
### Option 3: Own login code
- Pros: full control
- Cons: passwords and tokens are easy to get wrong; extra work with no benefit

## Consequences
### Positive
- Covers FR-ACC-01 to 05 and NFR-SEC-01 to 04 with little code.
### Negative
- The email limit may matter when many people sign up in one day. Not tested here.
- Password reset is not available in v1 (out of scope).
### Follow-up Actions
- [x] Set the password policy and token lifetime in the build (Task 18: 10+ characters, upper, lower, number; access and ID token 60 min, refresh 7 days)
- [ ] Add account deletion later if time allows (NFR-SEC-07) (Siva)
- [ ] Test: wrong password rejected, duplicate email rejected (needs the real Cognito, after deploy). Done in Task 20: no token blocked, user A cannot read user B's plans (Siva)

## Review Trigger
Email limit blocks sign-ups, or social login and password reset enter scope.

---
## Plain-Language Summary
**What we decided**: Cognito handles sign-up and login, with an email code to confirm each new account.
**What this means for the product**: Users sign up, confirm their email, log in, and see only their own plans.
**What this costs**: Nothing at this scale.
**What we're giving up**: Quick sign-up with any email, and password reset in v1.
**What would trigger a change**: Email limits, or new login needs.
