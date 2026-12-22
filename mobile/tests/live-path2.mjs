// Runs the mobile transport against the existing Compose stack with synthetic strokes.
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';
import { API_URL, api, setDrawingStorage, setTokens, setTokensChangedHandler } from '../src/api.js';
import { isDrawingOutcome, worksheetId } from '../src/problem/execution.js';
import { toPicturePoint } from '../src/problem/strokes.js';

const root = new URL('../../', import.meta.url);
const composeFiles = ['-f', 'docker-compose.yml', '-f', 'docker-compose.path-2.yml'];
const reports = new URL('reports/mobile-path2/', root);
const catalogue = JSON.parse(await readFile(new URL('services/path-2/contracts/path-2-challenges.json', root)));
await mkdir(reports, { recursive: true });

const memory = new Map();
const storage = { load: async key => memory.get(key), save: async (key, value) => memory.set(key, structuredClone(value)),
  clear: async key => memory.delete(key) };
setDrawingStorage(storage);
const realFetch = globalThis.fetch;
let childId;
let loseFirstResponse = true;
let refreshes = 0;
let access;
const dispatches = [];
const captured = new Set();
const observers = new Map();
const capture = [
  'import base64, sqlite3, sys, time',
  "db=sqlite3.connect('file:/data/path2.sqlite3?mode=ro', uri=True)",
  "print('ready', flush=True)",
  'deadline = time.monotonic() + 25',
  'while time.monotonic() < deadline:',
  "    row=db.execute('SELECT challenge,image FROM executions WHERE child=? AND request_id=?',sys.argv[1:]).fetchone()",
  '    if row and row[1]:',
  "        print(row[0]+' '+base64.b64encode(row[1]).decode(), flush=True)",
  '        break',
  '    time.sleep(0.025)',
].join('\n');

async function startObserver(requestId) {
  if (!observers.has(requestId)) {
    const process = spawn('docker', ['compose', ...composeFiles, 'exec', '-T', 'path-2', 'python', '-c', capture,
      childId, requestId], { cwd: fileURLToPath(root), stdio: ['ignore', 'pipe', 'inherit'] });
    const lines = createInterface({ input: process.stdout });
    const ready = new Promise((resolve, reject) => {
      lines.once('line', marker => marker === 'ready' ? resolve() : reject(new Error('PNG observer failed to start')));
      process.once('error', reject);
      process.once('close', () => reject(new Error('PNG observer closed before registration')));
    });
    const output = new Promise((resolve) => {
      lines.on('line', line => { if (line !== 'ready') resolve(line); });
      lines.once('close', () => resolve(''));
    });
    observers.set(requestId, { ready, output });
  }
  await observers.get(requestId).ready;
}

globalThis.fetch = async (url, opts) => {
  const body = url.includes('/sessions/') && url.endsWith('/executions') && opts?.method === 'POST'
    ? JSON.parse(opts.body) : null;
  if (body?.input.action === 'submit_drawing') await startObserver(body.request_id);
  const response = await realFetch(url, opts);
  if (url.endsWith('/auth/refresh') && response.ok) refreshes += 1;
  if (body?.input.action === 'submit_drawing' && response.ok) {
      const execution = await response.clone().json();
      dispatches.push({ body, id: execution.id });
      if (response.status === 201) {
        const line = await observers.get(body.request_id).output;
        if (line) {
          const [challenge, encoded] = line.split(' ');
          assert.equal(challenge, body.input.challenge_id);
          await writeFile(new URL(`${challenge}.png`, reports), Buffer.from(encoded, 'base64'));
          captured.add(challenge);
        }
        if (loseFirstResponse) {
          loseFirstResponse = false;
          throw new TypeError('Simulated connection loss after the actual Central response');
        }
      }
  }
  return response;
};

const account = { email: `mobile-${randomUUID()}@example.com`, password: randomUUID() };
await api.signup(account.email, account.password);
const pair = await api.login(account.email, account.password);
setTokensChangedHandler(tokens => { access = tokens.accessToken; });
// Deliberately unusable access token exercises the genuine Central refresh route.
setTokens({ accessToken: 'expired-test-token', refreshToken: pair.refresh_token });
const child = await api.createChild('Synthetic mobile validation');
childId = child.id;
assert.ok((await api.listChildren()).some(entry => entry.id === childId));
assert.equal(refreshes, 1);

const rows = [];
async function finishPending(run) {
  try {
    return await run;
  } catch (error) {
    if (!error.pending) throw error;
    const deadline = Date.now() + 180000;
    do {
      try {
        return await api.runDrawing(childId);
      } catch (retryError) {
        if (!retryError.pending) throw retryError;
        console.log('Drawing is still pending; resuming the same execution');
      }
    } while (Date.now() < deadline);
    throw error;
  }
}

try {
  const overview = await api.childOverview(childId);
  assert.deepEqual(overview.problem_solving, { done: 0, total: 5 });
  assert.equal(overview.skillsAvailable, false);
  for (const [index, row] of catalogue.challenges.entries()) {
    const current = await api.currentChallenge(childId);
    assert.equal(worksheetId(current.challenge), row.id);
    assert.equal(current.number, index + 1);
    assert.equal(current.tries, 0);
    const strokes = [[[123, 126], [172, 138], [223, 173]].map(([x, y]) => toPicturePoint(x * 2, y * 2, 800))];
    const options = { current, action: 'submit_drawing', strokes };
    let submission;
    if (index === 0) {
      await assert.rejects(api.runDrawing(childId, options), { pending: true });
      setDrawingStorage(storage);
      submission = await finishPending(api.runDrawing(childId));
      assert.deepEqual(dispatches[0], dispatches[1]);
    } else {
      const first = api.runDrawing(childId, options);
      assert.equal(api.runDrawing(childId, options), first);
      submission = await finishPending(first);
    }
    const { outcome, tries } = submission.output;
    assert.ok(isDrawingOutcome(outcome));
    assert.equal(tries, 1);
    const finished = (await api.runDrawing(childId, { current, action: 'complete_challenge' })).output;
    assert.deepEqual(finished.strokes, strokes);
    assert.equal(finished.next.challenge?.id ?? null, catalogue.challenges[index + 1]?.id ?? null);
    const progress = await api.challengeProgress(childId);
    assert.equal(progress.done, index + 1);
    assert.deepEqual(progress.items[index].strokes, strokes);
    const png = captured.has(row.id) ? await readFile(new URL(`${row.id}.png`, reports)) : null;
    if (png) assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [800, 600]);
    rows.push({ challenge: row.id, scene: current.challenge.scene, centralId: row.central_id,
      outcome, tries, progress: progress.done, next: finished.next.challenge?.id ?? null,
      capturedQueuedPng: !!png, strokes });
    console.log(row.id, outcome, `progress ${progress.done}/5`);
  }
  assert.ok((await api.currentChallenge(childId)).finished);
  const results = await realFetch(`${API_URL}/api/v1/children/${childId}/results?path=path_2`,
    { headers: { Authorization: `Bearer ${access}` } });
  assert.ok(results.ok);
  assert.equal((await results.json()).total, 5);
  await writeFile(new URL('live-results.json', reports),
    JSON.stringify({ runtime: 'Node using the mobile API client', refreshes, restoredPost: true, rows }, null, 2) + '\n');
} finally {
  await api.deleteChild(childId);
}
