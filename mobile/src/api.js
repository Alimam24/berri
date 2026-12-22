// Talks to the Berri Central Backend (/api/v1). The address comes from mobile/.env (written by 2-start.bat).
// The app never calls a Path service directly: activity steps go through Central sessions and executions,
// and read-only screens use Central's Path queries.
import { createDrawingExecutions } from './problem/execution.js';

export const API_URL = (process.env.EXPO_PUBLIC_API_URL || 'http://127.0.0.1:8100').replace(/\/+$/, '');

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
let onLoggedOut = null;
let onTokensChanged = null;
export function setTokens(value) {
  loginVersion += 1;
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

async function send(method, path, body, accessToken) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 25000);
  const headers = {};
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
  let res;
  try {
    res = await fetch(`${API_URL}/api/v1${path}`, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    });
  } catch (e) {
    throw new ApiError('Could not reach Berri.', { offline: true, code: 'offline' });
  } finally {
    clearTimeout(timer);
  }
  if (res.status === 204) return null;
  let data = null;
  try {
    data = await res.json();
  } catch (e) {
    data = null;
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

async function request(method, path, body) {
  if (tokens && !tokens.accessToken) await renew();
  const sent = tokens;
  const version = loginVersion;
  try {
    return await send(method, path, body, sent?.accessToken);
  } catch (e) {
    if (e.status === 401 && sent && tokens && loginVersion === version
        && (sent !== tokens || await renew()) && loginVersion === version && tokens) {
      return send(method, path, body, tokens.accessToken);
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
const asChild = (c) => ({ id: c.id, name: c.display_name });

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
    const s = await post('/sessions', { child_id: childId, path });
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

// Runs one activity step in a Path and returns what the Path wants the app to show.
// A step the Path refuses (blank drawing, quiz already sent...) becomes an ApiError with the Path's
// own code and child-friendly message.
async function step(childId, path, input, retried = false) {
  const sessionId = await sessionFor(childId, path);
  let ex;
  try {
    ex = await post(`/sessions/${sessionId}/executions`, { request_id: newId(), input });
  } catch (e) {
    // The session ended (timed out or replaced): start a new one and try once more.
    if (!retried && (e.code === 'CONFLICT' || e.code === 'NOT_FOUND')) {
      sessions.delete(`${childId}:${path}`);
      return step(childId, path, input, true);
    }
    throw e;
  }
  for (let i = 0; i < 40 && (ex.status === 'accepted' || ex.status === 'processing'); i += 1) {
    await wait(750);
    ex = await get(`/executions/${ex.id}`);
  }
  if (ex.status === 'failed') {
    // Central's code is always PROCESSING_FAILED; the Path's own code (e.g. blank_drawing) is in details.
    const err = ex.error || {};
    const code = (err.details && err.details.path_error_code) || err.code || 'failed';
    throw new ApiError(err.message || 'Something went wrong.', { status: 422, code });
  }
  if (ex.status !== 'completed') throw new ApiError('This is taking too long. Please try again.', { code: 'timeout' });
  return ex.output;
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
  createChild: async (name) => asChild(await post('/children', { display_name: name })),
  deleteChild: (childId) => del(`/children/${childId}`),
  childOverview: async (childId) => {
    const [child, p1, p2] = await Promise.allSettled([
      get(`/children/${childId}`),
      query(childId, 'path_1', 'overview'),
      query(childId, 'path_2', 'progress'),
    ]);
    if (child.status !== 'fulfilled') throw child.reason;
    return {
      child: asChild(child.value),
      skills: p1.status === 'fulfilled' ? p1.value.skills : [],
      skillsAvailable: p1.status === 'fulfilled',
      problem_solving: p2.status === 'fulfilled' ? { done: p2.value.done, total: p2.value.total } : null,
    };
  },

  // Path 1 · assessment
  skills: (childId) => query(childId, 'path_1', 'skills'),
  startAssessment: (childId, skillId) => step(childId, 'path_1', { action: 'start_assessment', skill_id: skillId }),
  getAssessment: (childId, id) => query(childId, 'path_1', 'assessment', { assessment_id: Number(id) }),
  saveAnswer: (childId, id, questionId, text) =>
    step(childId, 'path_1', { action: 'save_answer', assessment_id: Number(id), question_id: questionId, text }),
  submitAssessment: (childId, id) => step(childId, 'path_1', { action: 'submit_assessment', assessment_id: Number(id) }),
  report: (childId, id) => query(childId, 'path_1', 'report', { assessment_id: Number(id) }),

  // Path 1 · stories
  listStories: (childId) => query(childId, 'path_1', 'stories'),
  newStory: (childId, skillId) => step(childId, 'path_1', { action: 'new_story', skill_id: skillId }),
  getStory: (childId, id) => query(childId, 'path_1', 'story', { story_id: Number(id) }),
  storyProgress: (childId, id, scene) => step(childId, 'path_1', { action: 'story_progress', story_id: Number(id), scene }),
  storyAnswer: (childId, id, text) => step(childId, 'path_1', { action: 'story_answer', story_id: Number(id), text }),

  // Path 2 · drawing challenges
  currentChallenge: (childId) => query(childId, 'path_2', 'current'),
  pendingDrawing: (childId) => drawingExecutions.pending(childId),
  runDrawing: (childId, options) => drawingExecutions.run(childId, options),
  challengeProgress: (childId) => query(childId, 'path_2', 'progress'),
};
