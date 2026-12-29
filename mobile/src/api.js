// Talks to the Berri Central Backend (/api/v1). The address comes from mobile/.env (written by 2-start.bat).
// The app never calls a Path service directly: activity steps go through Central sessions and executions,
// and read-only screens use Central's Path queries.
import { createDrawingExecutions, isDrawingOutcome } from './problem/execution.js';
import { createPath1Executions } from './path1/executions.js';

export const API_URL = (process.env.EXPO_PUBLIC_API_URL || 'http://127.0.0.1:8100').replace(/\/+$/, '');
const REQUEST_ORIGIN = (process.env.EXPO_PUBLIC_API_PROXY_URL || API_URL).replace(/\/+$/, '');

export class ApiError extends Error {
  constructor(message, { status = 0, code = 'error', offline = false, details = null } = {}) {
    super(message);
    this.status = status;
    this.code = code;
    this.offline = offline; // true = could not reach the server at all
    this.details = details;
  }
}

// ---------- login tokens ----------
// The access token lasts 15 minutes; the refresh token renews it. Both are set by src/auth.js.
let tokens = null; // { accessToken, refreshToken }
let loginVersion = 0;
let account = null;
let onLoggedOut = null;
let onTokensChanged = null;
export function setTokens(value) {
  loginVersion += 1;
  account = value?.userId || value?.email || null;
  sessions.clear();
  tokens = value && value.refreshToken ? { accessToken: value.accessToken || null, refreshToken: value.refreshToken } : null;
}
// Called when the login can no longer be renewed (logged out elsewhere, expired).
export function setLoggedOutHandler(fn) {
  onLoggedOut = fn;
}
// Called with the new tokens after a renewal, so they can be saved on the device.
export function setTokensChangedHandler(fn) {
  onTokensChanged = fn;
}

async function send(method, path, body, accessToken, options = {}) {
  const controller = new AbortController();
  const cancel = () => controller.abort();
  if (options.signal?.aborted) cancel();
  options.signal?.addEventListener('abort', cancel, { once: true });
  const timer = setTimeout(cancel, options.timeout || 25000);
  const headers = {};
  if (body !== undefined) headers['Content-Type'] = options.mediaType || 'application/json';
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
  let res;
  let data = null;
  try {
    res = await (options.fetcher || fetch)(`${REQUEST_ORIGIN}/api/v1${path}`, {
      method,
      headers,
      body: options.mediaType || body === undefined ? body : JSON.stringify(body),
      signal: controller.signal,
      ...(options.fetcher ? { redirect: 'error' } : {}),
    });
    if (res.status === 204) return null;
    if (res.ok && options.binaryResponse) return await res.arrayBuffer();
    try {
      data = await res.json();
    } catch (e) {
      if (controller.signal.aborted) throw e;
    }
  } catch (e) {
    throw new ApiError('Could not reach Berri.', { offline: true, code: 'offline' });
  } finally {
    clearTimeout(timer);
    options.signal?.removeEventListener('abort', cancel);
  }
  if (!res.ok) {
    const err = (data && data.error) || {};
    let message = typeof err.message === 'string' ? err.message : 'Something went wrong.';
    if (err.code === 'INVALID_REQUEST' && Array.isArray(err.details) && err.details[0] && err.details[0].message) {
      message = err.details[0].message.replace(/^Value error, /, '');
    }
    throw new ApiError(message, { status: res.status, code: err.code || 'error', details: err.details });
  }
  return data;
}

let renewing = null; // one renewal at a time, shared by all waiting requests
async function renew() {
  if (!tokens) return false;
  if (!renewing) {
    const refreshToken = tokens.refreshToken;
    renewing = send('POST', '/auth/refresh', { refresh_token: refreshToken })
      .then((pair) => {
        if (tokens?.refreshToken !== refreshToken) return false;
        tokens = { accessToken: pair.access_token, refreshToken: pair.refresh_token };
        if (onTokensChanged) onTokensChanged(tokens);
        return true;
      })
      .catch((e) => {
        if (e.offline || e.status >= 500 || e.status === 429) throw e;
        if (tokens?.refreshToken !== refreshToken) return false;
        tokens = null;
        if (onLoggedOut) onLoggedOut();
        return false;
      })
      .finally(() => {
        renewing = null;
      });
  }
  return renewing;
}

async function request(method, path, body, options) {
  const version = loginVersion;
  if (tokens && !tokens.accessToken) await renew();
  if (loginVersion !== version) throw new ApiError('Please log in again.', { status: 401 });
  const sent = tokens;
  try {
    return await send(method, path, body, sent?.accessToken, options);
  } catch (e) {
    if (options?.mediaType && e.status === 401 && sent && tokens && loginVersion === version) {
      if (sent === tokens) await renew();
      throw new ApiError('Your login needed to refresh. Please record again.', { status: 401 });
    }
    if (e.status === 401 && sent && tokens && loginVersion === version
        && (sent !== tokens || await renew()) && loginVersion === version && tokens) {
      return send(method, path, body, tokens.accessToken, options);
    }
    if (e.status === 401 && loginVersion === version && onLoggedOut) onLoggedOut();
    throw e;
  }
}

const get = (p) => request('GET', p);
const post = (p, b) => request('POST', p, b || {});
const del = (p) => request('DELETE', p);

// ---------- helpers ----------
function newId() {
  // UUID v4, used as the idempotency key of each activity step
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    return (c === 'x' ? r : (r & 0x3) | 0x8).toString(16);
  });
}
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const asChild = (c) => ({
  id: c.id, name: c.display_name, ageYears: c.age_years ?? null, relationship: c.relationship, updatedAt: c.updated_at,
});

// Read-only data held by a Path (quiz questions, stories, the current drawing challenge...)
async function query(childId, path, name, params = {}) {
  const res = await post(`/children/${childId}/paths/${path}/queries`, { query: name, params });
  return res.result;
}

// One activity session per child and Path, reused while it stays active.
const sessions = new Map();
async function sessionFor(childId, path) {
  const key = `${childId}:${path}`;
  if (!sessions.has(key)) {
    const version = loginVersion;
    const s = await post('/sessions', { child_id: childId, path });
    if (loginVersion !== version) throw new ApiError('Please log in again.', { status: 401 });
    sessions.set(key, s.id);
  }
  return sessions.get(key);
}

let drawingExecutions;
export function setDrawingStorage(storage) {
  drawingExecutions = createDrawingExecutions({
    get, post, newId, wait, storage,
    sessionFor: (childId, renewSession) => {
      if (renewSession) sessions.delete(`${childId}:path_2`);
      return sessionFor(childId, 'path_2');
    },
  });
}

let path1Executions;
export function setPath1Storage(storage) {
  path1Executions = createPath1Executions({
    get, post, newId, wait, storage,
    identity: () => ({ account, version: loginVersion }),
    sessionFor: (childId, renewSession) => {
      if (renewSession) sessions.delete(childId + ':path_1');
      return sessionFor(childId, 'path_1');
    },
  });
}

function path1Audio(child, action, params, body, options) {
  const queryString = Object.entries(params)
    .map(([key, value]) => key + '=' + encodeURIComponent(value)).join('&');
  return request('POST', '/children/' + child + '/paths/path_1/' + action + '?' + queryString,
    body, { ...options, timeout: 78000 });
}

// ---------- the app's API ----------
export const api = {
  health: () => send('GET', '/health'),

  // Parent accounts (each returns the token pair from Central)
  signup: (email, password) => send('POST', '/auth/register', { email, password }),
  login: (email, password) => send('POST', '/auth/login', { email, password }),
  logout: async () => {
    const refreshToken = tokens && tokens.refreshToken;
    sessions.clear();
    if (refreshToken) await send('POST', '/auth/logout', { refresh_token: refreshToken });
  },

  listChildren: async () => (await get('/children')).map(asChild),
  getChild: async (childId) => asChild(await get(`/children/${childId}`)),
  createChild: async (name) => asChild(await post('/children', { display_name: name })),
  updateChildAge: async (childId, ageYears) => asChild(await request('PATCH', `/children/${childId}`, {
    age_years: ageYears,
  })),
  recommendationHistory: (childId, limit = 20, offset = 0) =>
    get(`/children/${childId}/recommendation-requests?limit=${limit}&offset=${offset}`),
  recommendationBatch: (childId, requestId) => get(`/children/${childId}/recommendation-requests/${requestId}`),
  generateRecommendations: (childId, clientRequestId, topK = 5) =>
    post(`/children/${childId}/recommendation-requests`, { client_request_id: clientRequestId, top_k: topK }),
  completeRecommendation: (childId, recommendationId, body) =>
    post(`/children/${childId}/recommendations/${recommendationId}/completion-feedback`, body),
  newRequestId: newId,
  deleteChild: (childId) => del(`/children/${childId}`),
  childOverview: async (childId) => {
    const [child, p1, p2] = await Promise.allSettled([
      api.getChild(childId),
      query(childId, 'path_1', 'overview'),
      query(childId, 'path_2', 'progress'),
    ]);
    if (child.status !== 'fulfilled') throw child.reason;
    return {
      child: child.value,
      skills: p1.status === 'fulfilled' ? p1.value.skills : [],
      skillsAvailable: p1.status === 'fulfilled',
      problem_solving: p2.status === 'fulfilled' ? { done: p2.value.done, total: p2.value.total } : null,
    };
  },

  // Path 1 · activity and read-only state
  skills: (childId) => query(childId, 'path_1', 'skills'),
  getAssessment: (childId, id) => query(childId, 'path_1', 'assessment', { assessment_id: Number(id) }),
  report: (childId) => query(childId, 'path_1', 'report'),
  childProgress: (childId) => get(`/children/${childId}/progress`),
  listStories: (childId) => query(childId, 'path_1', 'stories'),
  getStory: (childId, id) => query(childId, 'path_1', 'story', { story_id: Number(id) }),
  path1Pending: (childId, key) => path1Executions.pending(childId, key),
  path1Run: (childId, key, input) => path1Executions.run(childId, key, input),
  listen: (childId, activity, part, options) =>
    path1Audio(childId, 'listen', { ...activity, part }, undefined, { ...options, binaryResponse: true }),
  transcribe: (childId, activity, bytes, mediaType, options) =>
    path1Audio(childId, 'transcribe', activity, bytes, { ...options, mediaType }),

  // Path 2 · drawing challenges
  currentChallenge: (childId) => query(childId, 'path_2', 'current'),
  pendingDrawing: (childId, replayId) => drawingExecutions.pending(childId, replayId),
  runDrawing: (childId, options, replayId) => drawingExecutions.run(childId, options, replayId),
  challengeProgress: (childId) => query(childId, 'path_2', 'progress'),
  challengeOutcomes: async (childId) => {
    const outcomes = Object.create(null);
    let offset = 0;
    let total;
    do {
      const page = await get(`/children/${childId}/results?path=path_2&limit=100&offset=${offset}`);
      for (const { summary } of page.items) {
        if (summary.activity === 'drawing_challenge' && isDrawingOutcome(summary.outcome)) {
          outcomes[summary.challenge_id] ??= summary.outcome;
        }
      }
      offset += page.items.length;
      total = page.items.length ? page.total : offset;
    } while (offset < total);
    return outcomes;
  },
};
