import { getToken } from '../auth/authStore.js';

// API client for the backend (Task 20 handlers).
//
// Routes, matching backend/src/project_nutrition/handlers/api.py:
//   POST/GET /profiles, GET/PUT/DELETE /profiles/{id}
//   POST /jobs, GET /jobs/{id}
//   GET /plans, GET/DELETE /plans/{id}, PUT /plans/{id}/locks
//
// The backend answers errors as { error: { code, message, fields? } }.
// Every call sends the Cognito token in Authorization; without it the API
// rejects the call, as required (FR-ACC-04).

const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? '';

export class ApiError extends Error {
  constructor(status, code, message, fields) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.fields = fields ?? [];
  }
}

async function request(method, path, { body, signal } = {}) {
  const headers = { Accept: 'application/json' };
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers['Content-Type'] = 'application/json';

  let response;
  try {
    response = await fetch(`${BASE_URL}${path}`, {
      method,
      headers,
      signal,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch (error) {
    if (error.name === 'AbortError') throw error;
    throw new ApiError(0, 'network_error', 'Cannot reach the server. Check your connection and try again.');
  }

  if (response.status === 204) return null;

  let payload = null;
  try {
    payload = await response.json();
  } catch {
    // Non-JSON body; fall through to the status check below.
  }

  if (!response.ok) {
    const detail = payload?.error ?? {};
    throw new ApiError(
      response.status,
      detail.code ?? 'server_error',
      detail.message ?? 'Something went wrong. Please try again.',
      detail.fields
    );
  }
  return payload;
}

export const api = {
  // Profiles (Task 23 uses these)
  createProfile: (data) => request('POST', '/profiles', { body: data }),
  listProfiles: () => request('GET', '/profiles'),
  getProfile: (id) => request('GET', `/profiles/${encodeURIComponent(id)}`),
  updateProfile: (id, data) => request('PUT', `/profiles/${encodeURIComponent(id)}`, { body: data }),
  deleteProfile: (id) => request('DELETE', `/profiles/${encodeURIComponent(id)}`),

  // Plan jobs (Task 24 uses these)
  startJob: (data) => request('POST', '/jobs', { body: data }),
  getJob: (id) => request('GET', `/jobs/${encodeURIComponent(id)}`),

  // Saved plans and locks (Tasks 24-25 use these)
  listPlans: () => request('GET', '/plans'),
  getPlan: (id) => request('GET', `/plans/${encodeURIComponent(id)}`),
  deletePlan: (id) => request('DELETE', `/plans/${encodeURIComponent(id)}`),
  setLocks: (id, data) => request('PUT', `/plans/${encodeURIComponent(id)}/locks`, { body: data }),
};
