// Auth state for the app (Task 22).
//
// When the Cognito settings are present (VITE_COGNITO_*), all sign-up, login
// and logout calls go to Amazon Cognito (ADR-0009) through ./cognito.js.
// Before the stack is deployed there are no settings, so a local placeholder
// keeps the app usable in development; it is clearly not real auth.
//
// The ID token is the only credential the app keeps. The backend never trusts
// a user ID sent by the browser; it reads `sub` from the verified token.

import * as cognito from './cognito.js';

const STORAGE_KEY = 'pn.session';

let currentUser = null;
const listeners = new Set();

function readStored() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

function persist(session) {
  try {
    if (session) localStorage.setItem(STORAGE_KEY, JSON.stringify(session));
    else localStorage.removeItem(STORAGE_KEY);
  } catch {
    // Storage unavailable (private mode): session lives in memory only.
  }
}

function setSession(session) {
  currentUser = session;
  persist(session);
  for (const notify of listeners) notify(session);
}

export function initAuth() {
  currentUser = readStored();
  return currentUser;
}

/** Ask Cognito for a fresh session (refreshes the token if it expired). */
export async function restoreSession() {
  if (!cognito.isCognitoConfigured) return currentUser;
  const user = await cognito.restoreSession();
  setSession(user); // may be null: the user signs in again
  return user;
}

export function getSession() {
  return currentUser;
}

export function getToken() {
  return currentUser ? currentUser.idToken : null;
}

export function subscribe(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export const isRealAuthAvailable = cognito.isCognitoConfigured;

// --- Cognito-backed actions -------------------------------------------------

export async function signIn(email, password) {
  if (!cognito.isCognitoConfigured) return localSignIn(email);
  const { user, needsConfirmation } = await cognito.signIn(email, password);
  if (needsConfirmation) return { needsConfirmation: true, email: email.toLowerCase() };
  setSession(user);
  return user;
}

export async function signUp(email, password) {
  if (!cognito.isCognitoConfigured) return localSignUp(email);
  return cognito.signUp(email, password);
}

export async function confirmSignUp(email, code) {
  if (!cognito.isCognitoConfigured) return { email: email.toLowerCase(), confirmed: true };
  return cognito.confirmSignUp(email, code);
}

export async function resendCode(email) {
  if (!cognito.isCognitoConfigured) return;
  return cognito.resendCode(email);
}

export async function signOut() {
  if (cognito.isCognitoConfigured) await cognito.signOut();
  setSession(null);
}

// --- Local placeholder (development before the stack is deployed) ----------

function localSignIn(email) {
  const session = {
    userId: email.toLowerCase(),
    email: email.toLowerCase(),
    idToken: 'local-placeholder-token',
  };
  setSession(session);
  return session;
}

function localSignUp(email) {
  return { email: email.toLowerCase(), confirmationRequired: true };
}
