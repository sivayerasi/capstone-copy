// Real authentication against Amazon Cognito (ADR-0009, Task 22).
//
// The SAM template sets the rules this module follows:
//   - sign in with the email address, case-insensitive
//   - sign-in uses SRP, so the password never leaves the browser in clear text
//   - new users confirm their email with a code Cognito emails them
//   - password: at least 10 characters with upper case, lower case and a number
//   - user existence errors are hidden by Cognito (PreventUserExistenceErrors)
//
// Every failure becomes an AuthError with a message that says what to do.

import {
  CognitoUserPool,
  CognitoUser,
  AuthenticationDetails,
} from 'amazon-cognito-identity-js';

const REGION = import.meta.env.VITE_COGNITO_REGION;
const USER_POOL_ID = import.meta.env.VITE_COGNITO_USER_POOL_ID;
const CLIENT_ID = import.meta.env.VITE_COGNITO_CLIENT_ID;

export const isCognitoConfigured = Boolean(
  REGION && USER_POOL_ID && CLIENT_ID
);

const userPool = isCognitoConfigured
  ? new CognitoUserPool({ UserPoolId: USER_POOL_ID, ClientId: CLIENT_ID })
  : null;

export class AuthError extends Error {}

function fail(error) {
  const code = error?.code ?? error?.name ?? '';
  const map = {
    NotAuthorizedException: 'Incorrect email or password.',
    UserNotFoundException: 'Incorrect email or password.',
    UsernameExistsException: 'An account with this email already exists. Log in instead.',
    CodeMismatchException: 'That code is not right. Check the email and try again.',
    ExpiredCodeException: 'That code has expired. Send a new one.',
    LimitExceededException: 'Too many attempts. Wait a minute and try again.',
    TooManyRequestsException: 'Too many attempts. Wait a minute and try again.',
    TooManyFailedAttemptsException: 'Too many failed attempts. Wait a minute and try again.',
    InvalidParameterException:
      code === 'InvalidParameterException' && /password/i.test(error?.message ?? '')
        ? 'The password needs at least 10 characters with an upper case letter, a lower case letter and a number.'
        : 'Please check what you typed and try again.',
    InvalidPasswordException:
      'The password needs at least 10 characters with an upper case letter, a lower case letter and a number.',
    NetworkError: 'Cannot reach the sign-in service. Check your connection and try again.',
  };
  throw new AuthError(
    map[code]
      ?? `Sign-in failed. Please try again. (${code || 'unknown error'})`
  );
}

// Wrap a Cognito callback API in a promise.
function call(fn) {
  return new Promise((resolve, reject) => fn((err, result) => (err ? reject(err) : resolve(result))));
}

function cognitoUserFor(email) {
  return new CognitoUser({ Pool: userPool, Username: email });
}

function sessionToUser(session, email) {
  const idToken = session.getIdToken();
  return {
    userId: idToken.payload.sub,
    email: idToken.payload.email ?? email,
    idToken: idToken.getJwtToken(),
  };
}

/** Create the account. Cognito emails a confirmation code to the user. */
export async function signUp(email, password) {
  if (!userPool) throw new AuthError('Sign-in is not set up yet.');
  try {
    await call((cb) =>
      userPool.signUp(email, password, [{ Name: 'email', Value: email }], null, cb)
    );
    return { email: email.toLowerCase(), confirmationRequired: true };
  } catch (error) {
    fail(error);
  }
}

/** Confirm the emailed code. Returns true, or throws an AuthError. */
export async function confirmSignUp(email, code) {
  if (!userPool) throw new AuthError('Sign-in is not set up yet.');
  try {
    await call((cb) => cognitoUserFor(email).confirmRegistration(code, true, cb));
    return true;
  } catch (error) {
    const code_ = error?.code ?? error?.name ?? '';
    // "already confirmed" is fine: the user only needs to log in.
    if (code_ === 'NotAuthorizedException' && /already confirmed/i.test(error?.message ?? '')) {
      return true;
    }
    fail(error);
  }
}

/** Resend the confirmation code. */
export async function resendCode(email) {
  if (!userPool) throw new AuthError('Sign-in is not set up yet.');
  try {
    await call((cb) => cognitoUserFor(email).resendConfirmationCode(cb));
  } catch (error) {
    fail(error);
  }
}

/** Sign in with SRP. On success returns the user for the app session. */
export async function signIn(email, password) {
  if (!userPool) throw new AuthError('Sign-in is not set up yet.');
  const details = new AuthenticationDetails({ Username: email, Password: password });
  const user = cognitoUserFor(email);
  try {
    // onSuccess hands over the session as its only argument, so it must be
    // wrapped: the shared `call` helper treats the first callback argument
    // as an error (Cognito's other callbacks follow the (err, result) shape).
    const session = await call((cb) => user.authenticateUser(details, {
      onSuccess: (result) => cb(null, result),
      onFailure: (err) => {
        // A user who has not confirmed yet gets this error: report it as such.
        if ((err?.code ?? err?.name) === 'UserNotConfirmedException') {
          err.needsConfirmation = true;
          err.code = 'UserNotConfirmedException';
        }
        cb(err);
      },
      newPasswordRequired: () => cb(Object.assign(new Error('New password required.'), { code: 'NewPasswordRequired' })),
    }));
    return { user: sessionToUser(session, email), needsConfirmation: false };
  } catch (error) {
    if ((error?.code ?? error?.name) === 'UserNotConfirmedException') {
      return { user: null, needsConfirmation: true, email: email.toLowerCase() };
    }
    fail(error);
  }
}

/** Restore a session from the browser storage, refreshing the token if needed. */
export async function restoreSession() {
  if (!userPool) return null;
  const cached = userPool.getCurrentUser();
  if (!cached) return null;
  try {
    const session = await call((cb) => cached.getSession(cb));
    return sessionToUser(session, session.getIdToken().payload.email);
  } catch {
    return null; // expired or revoked: the user signs in again
  }
}

/** Sign out everywhere for this user. */
export async function signOut() {
  const cached = userPool?.getCurrentUser();
  if (!cached) return;
  try {
    await call((cb) => cached.globalSignOut(cb));
  } catch {
    cached.signOut(); // still clear the local session
  }
}
