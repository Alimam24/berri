// The parent's login on this device.
// The refresh token is kept in AsyncStorage so the parent stays logged in after closing the app;
// src/api.js renews the short-lived access token with it when needed.
import { useEffect, useState } from 'react';
import { router } from 'expo-router';
import { api, API_URL, setDrawingStorage, setPath1Storage, setLoggedOutHandler, setTokens, setTokensChangedHandler } from './api';
import { drawingJobs, path1Jobs, prefs, session as stored } from './storage';

setDrawingStorage(drawingJobs(API_URL));
setPath1Storage(path1Jobs(API_URL));

let current = null; // { accessToken, refreshToken, email } or null
const listeners = new Set();

function set(value) {
  current = value;
  setTokens(value);
  listeners.forEach((fn) => fn(current));
}

function goToStart(path) {
  if (router.canDismiss()) router.dismissAll();
  router.replace(path);
}

// The server no longer accepts this login (logged out elsewhere or expired).
setLoggedOutHandler(() => {
  if (!current) return;
  set(null);
  stored.clear();
  goToStart('/login');
});

// A renewed login: keep the new refresh token (the old one no longer works).
setTokensChangedHandler((tokens) => {
  if (!current) return;
  current = { ...current, ...tokens };
  stored.save(current);
});

// Called once when the app starts, before any screen is shown.
export async function restoreSession() {
  const saved = await stored.load();
  // Logins saved by the older prototype backend have no refresh token: ask to log in again.
  set(saved && saved.refreshToken ? saved : null);
  if (saved && !saved.refreshToken) await stored.clear();
}

// result = the token pair returned by /auth/login or /auth/register
export async function finishLogin(result, { setup = false } = {}) {
  const value = { accessToken: result.access_token, refreshToken: result.refresh_token, email: result.user.email, userId: result.user.id };
  set(value);
  await stored.save(value);
  if (setup) goToStart('/children/new?setup=1');
  else await resumeParent();
}

export async function resumeParent(visible = () => true) {
  const active = current;
  if (!active) return;
  const account = active.userId || active.email;
  let path = '/children';
  try {
    const [last, children] = await Promise.all([prefs.lastChild(API_URL, account), api.listChildren()]);
    if (last && children.some((child) => child.id === last)) path = `/child/${last}`;
  } catch {
    // The child list can retry, and an expired session is handled by the API.
  }
  if (visible() && current && (current.userId || current.email) === account) goToStart(path);
}

export async function logOut() {
  try {
    await api.logout();
  } catch (e) {
    // offline: still log out on this device
  }
  set(null);
  await stored.clear();
  goToStart('/');
}

export function useSession() {
  const [value, setValue] = useState(current);
  useEffect(() => {
    listeners.add(setValue);
    return () => listeners.delete(setValue);
  }, []);
  return value;
}

export function useAccount() {
  const value = useSession();
  return value?.userId || value?.email;
}
