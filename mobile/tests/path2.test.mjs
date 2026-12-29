import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import { createDrawingExecutions, drawingInput, worksheetId } from '../src/problem/execution.js';
import { toPicturePoint } from '../src/problem/strokes.js';

const current = { challenge: { id: 'PS-101', scene: 'PS-101' } };
const options = { current, action: 'submit_drawing', strokes: [[[20, 30], [100, 120]]] };
const output = { submission_id: 1, outcome: 'partially_correct', tries: 1, promote_continue: false };
const execution = (status, extra = {}) => ({ id: 'execution', request_id: 'key', status, ...extra });

function memory() {
  let job;
  return { load: async () => job, save: async (_, value) => { job = structuredClone(value); }, clear: async () => { job = null; } };
}

function fixture(dependencies = {}) {
  return createDrawingExecutions({
    get: async () => execution('completed', { output }),
    post: async () => execution('accepted'),
    storage: memory(),
    sessionFor: async () => 'session',
    newId: () => 'key',
    wait: async () => {},
    ...dependencies,
  });
}

test('all five mapped PNGs are byte-identical to the deployed 800x600 worksheets', async () => {
  const service = new URL('../../services/path-2/', import.meta.url);
  const catalogue = JSON.parse(await readFile(new URL('contracts/path-2-challenges.json', service)));
  const registry = await readFile(new URL('../src/problem/scenes.js', import.meta.url), 'utf8');
  for (const row of catalogue.challenges) {
    assert.equal(worksheetId(row), row.id);
    assert.ok(registry.includes(`'${row.id}': require('../../assets/worksheets/${row.asset_key}')`));
    const mobile = await readFile(new URL(`../assets/worksheets/${row.asset_key}`, import.meta.url));
    const model = await readFile(new URL(`scenes/${row.asset_key}`, service));
    assert.deepEqual(mobile, model);
    assert.deepEqual([mobile.readUInt32BE(16), mobile.readUInt32BE(20)], [800, 600]);
  }
  assert.equal(worksheetId({ id: 'PS-101', scene: 'PS-111' }), null);
  assert.equal(worksheetId({ id: 'river', scene: 'river' }), null);
});

test('stroke payload stays in the same logical coordinates across viewport sizes and rejects invalid data', () => {
  assert.deepEqual(toPicturePoint(160, 100, 400), toPicturePoint(320, 200, 800));
  assert.deepEqual(toPicturePoint(500, -4, 400), [400, 0]);
  assert.deepEqual(drawingInput(current.challenge, options.strokes),
    { action: 'submit_drawing', challenge_id: 'PS-101', strokes: options.strokes });
  assert.throws(() => drawingInput({ id: 'PS-101', scene: 'river' }, []), { code: 'worksheet_unavailable' });
  assert.throws(() => drawingInput(current.challenge, [[[Infinity, 0]]]), { code: 'bad_strokes' });
  assert.throws(() => drawingInput(current.challenge, Array.from({ length: 601 }, () => [])), { code: 'bad_strokes' });
});

test('duplicate taps share a POST and the Central ID matches the worksheet', async () => {
  let posts = 0;
  const controller = fixture({ post: async (route, body) => {
    posts += 1;
    assert.equal(route, '/sessions/session/executions');
    assert.equal(body.challenge_id, 'p2.PS-101');
    assert.equal(body.input.challenge_id, 'PS-101');
    return execution('accepted');
  } });
  const first = controller.run('child', options);
  assert.equal(first, controller.run('child', options));
  assert.deepEqual((await first).output, output);
  assert.equal(posts, 1);
});

test('a lost POST response reuses the same request and exact body after reopening', async () => {
  const storage = memory();
  let sent;
  const interrupted = fixture({ storage, post: async (route, body) => {
    sent = { route, body };
    throw Object.assign(new Error('Disconnected'), { offline: true });
  } });
  await assert.rejects(interrupted.run('child', options), { pending: true });
  const reopened = fixture({ storage, post: async (route, body) => {
    assert.deepEqual({ route, body }, sent);
    return execution('accepted');
  } });
  assert.deepEqual((await reopened.run('child')).output, output);
});

test('replay retries keep a separate pending job from the next first attempt', async () => {
  const jobs = new Map();
  const storage = {
    load: async (key) => jobs.get(key),
    save: async (key, job) => jobs.set(key, job),
    clear: async (key) => jobs.delete(key),
  };
  const next = { ...options, current: { challenge: { id: 'PS-104', scene: 'PS-104' } } };
  let replayBody;
  const interrupted = fixture({ storage, post: async (_, body) => {
    if (body.input.replay) replayBody = body;
    throw Object.assign(new Error('Disconnected'), { offline: true });
  } });
  await assert.rejects(interrupted.run('child', next), { pending: true });
  await assert.rejects(interrupted.run('child', options, 'PS-101'), { pending: true });
  assert.equal(replayBody.input.replay, true);
  assert.equal((await interrupted.pending('child')).input.challenge_id, 'PS-104');

  const reopened = fixture({ storage, post: async (_, body) => {
    assert.deepEqual(body, replayBody);
    return execution('accepted');
  } });
  await reopened.run('child', undefined, 'PS-101');
  assert.equal(await reopened.pending('child', 'PS-101'), undefined);
  assert.equal((await reopened.pending('child')).input.challenge_id, 'PS-104');
});

test('polling timeout and missing terminal output retain the execution ID for GET-only recovery', async () => {
  const storage = memory();
  const slow = fixture({ storage, pollLimit: 1, get: async () => execution('processing') });
  await assert.rejects(slow.run('child', options), { code: 'pending' });
  const disconnected = fixture({ storage, get: async () => execution('completed', { output: null }) });
  await assert.rejects(disconnected.run('child'), { code: 'pending' });
  const reopened = fixture({ storage, post: async () => assert.fail('must resume by GET'), get: async path => {
    assert.equal(path, '/executions/execution');
    return execution('completed', { output });
  } });
  assert.deepEqual((await reopened.run('child')).output, output);
});

test('an inactive Central session renews while retaining the request ID', async () => {
  const calls = [];
  const controller = fixture({
    sessionFor: async (_, renew) => renew ? 'new' : 'old',
    post: async (route, body) => {
      calls.push([route, body.request_id]);
      if (route.includes('/old/')) throw Object.assign(new Error('Start a new session first.'), { code: 'CONFLICT', status: 409 });
      return execution('accepted');
    },
  });
  await controller.run('child', options);
  assert.deepEqual(calls, [['/sessions/old/executions', 'key'], ['/sessions/new/executions', 'key']]);
});

test('unsupported result and definitive validation failure do not turn into retryable drawing jobs', async () => {
  const unknown = fixture({ get: async () => execution('completed', { output: { ...output, outcome: 'ineffective' } }) });
  await assert.rejects(unknown.run('child', options), { code: 'unsupported_result' });
  assert.equal(await unknown.pending('child'), null);
  const rejected = fixture({ post: async () => { throw Object.assign(new Error('Unsupported'), { status: 422 }); } });
  await assert.rejects(rejected.run('child', options), { status: 422 });
  assert.equal(await rejected.pending('child'), null);
});
