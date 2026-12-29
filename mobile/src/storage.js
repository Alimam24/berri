// Small things kept on the device (works without internet).
import AsyncStorage from '@react-native-async-storage/async-storage';

async function getJSON(key) {
  try {
    const raw = await AsyncStorage.getItem(key);
    return raw ? JSON.parse(raw) : null;
  } catch (e) {
    return null;
  }
}

async function setJSON(key, value) {
  try {
    await AsyncStorage.setItem(key, JSON.stringify(value));
  } catch (e) {
    // storage full or unavailable: drawing still works, it just isn't saved
  }
}

async function remove(key) {
  try {
    await AsyncStorage.removeItem(key);
  } catch (e) {}
}

// The parent's login: { accessToken, refreshToken, email }. Kept until they log out.
export const session = {
  load: () => getJSON('berri.session'),
  save: (value) => setJSON('berri.session', value),
  clear: () => remove('berri.session'),
};

// Path 2: the drawing in progress, so a child who leaves the app can continue later.
const draftKey = (childId) => `berri.p2.draft.${childId}`;
const levelDraftKey = (childId, replayId) => replayId
  ? `${draftKey(childId)}.replay.${replayId}` : draftKey(childId);
export const drafts = {
  async load(childId, replayId) {
    const key = levelDraftKey(childId, replayId);
    await draftWrites.get(key)?.catch(() => {});
    return getJSON(key);
  },
  save: (childId, challengeId, strokes, replayId) => writeDraft(levelDraftKey(childId, replayId),
    () => setJSON(levelDraftKey(childId, replayId), { challengeId, strokes, savedAt: Date.now() })),
  clear: (childId, replayId) => writeDraft(levelDraftKey(childId, replayId), () => remove(levelDraftKey(childId, replayId))),
};

// Keep the original submission and IDs until Central supplies a definitive result.
function jobs(prefix, apiUrl) {
  const key = (id) => prefix + '.' + apiUrl + '.' + id;
  return {
    async load(childId) {
      const raw = await AsyncStorage.getItem(key(childId));
      return raw ? JSON.parse(raw) : null;
    },
    save: (childId, job) => AsyncStorage.setItem(key(childId), JSON.stringify(job)),
    clear: (childId) => AsyncStorage.removeItem(key(childId)),
  };
}

export const drawingJobs = (apiUrl) => jobs('berri.p2.execution', apiUrl);
export const path1Jobs = (apiUrl) => jobs('berri.p1.execution', apiUrl);

// Order writes for the same draft across unmounts and quick reopens.
const draftWrites = new Map();
function writeDraft(key, write) {
  const task = (draftWrites.get(key) || Promise.resolve()).catch(() => {}).then(write);
  draftWrites.set(key, task);
  const release = () => { if (draftWrites.get(key) === task) draftWrites.delete(key); };
  task.then(release, release);
  return task;
}

export const activityDrafts = {
  key: (...scope) => 'berri.activityDraft.' + JSON.stringify(scope),
  async load(key) {
    await draftWrites.get(key)?.catch(() => {});
    const raw = await AsyncStorage.getItem(key);
    return raw === null ? null : JSON.parse(raw);
  },
  save: (key, value) => writeDraft(key, () => AsyncStorage.setItem(key, JSON.stringify(value))),
  clear: (key) => writeDraft(key, () => AsyncStorage.removeItem(key)),
};

// Path 2: the toolbar hint is shown on the first drawing only.
export const hints = {
  toolbarSeen: async () => (await getJSON('berri.p2.toolbarHint')) === true,
  markToolbarSeen: () => setJSON('berri.p2.toolbarHint', true),
};

const lastChildKey = (apiUrl, account) => 'berri.lastChild.' + JSON.stringify([apiUrl, account]);

export const prefs = {
  sounds: async () => (await getJSON('berri.sounds')) !== false,
  setSounds: (on) => setJSON('berri.sounds', !!on),
  avatar: (childId) => getJSON(`berri.avatar.${childId}`),
  setAvatar: (childId, fruit) => setJSON(`berri.avatar.${childId}`, fruit),
  clearAvatar: (childId) => remove(`berri.avatar.${childId}`),
  lastChild: (apiUrl, account) => getJSON(lastChildKey(apiUrl, account)),
  setLastChild: (apiUrl, account, childId) => setJSON(lastChildKey(apiUrl, account), childId),
};
