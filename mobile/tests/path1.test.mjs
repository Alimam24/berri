import assert from 'node:assert/strict';
import test from 'node:test';
import { createPath1Executions } from '../src/path1/executions.js';

const input = { action: 'save_answer', assessment_id: 3, question_id: 'Q1', text: '', skipped: true };
const unknown = Object.assign(new Error('offline'), { status: 0, offline: true });
const child = 'child-1';
const key = 'quiz-save:3';

function setup() {
  const jobs = new Map();
  let counter = 0;
  const calls = [];
  const state = { account: 'account-1', version: 1 };
  const deps = {
    storage: {
      load: async (id) => jobs.get(id),
      save: async (id, job) => { jobs.set(id, structuredClone(job)); },
      clear: async (id) => { jobs.delete(id); },
    },
    identity: () => ({ ...state }),
    sessionFor: async () => 'session-1',
    newId: () => String(++counter),
    wait: async () => {},
    post: async (route, body) => {
      calls.push(['POST', route, body]);
      return { id: 'e1', request_id: body.request_id, status: 'completed', output: { ok: true } };
    },
    get: async (route) => {
      calls.push(['GET', route]);
      return { id: 'e1', request_id: '1', status: 'completed', output: { ok: true } };
    },
    pollLimit: 0,
  };
  return { deps, jobs, calls, state };
}

test('lost response replays the original request and session after restart', async () => {
  const { deps, calls } = setup();
  const send = deps.post;
  let drop = true;
  deps.post = async (...args) => {
    const ex = await send(...args);
    if (drop) throw unknown;
    return ex;
  };
  await assert.rejects(createPath1Executions(deps).run(child, key, input), { pending: true });
  drop = false;
  deps.sessionFor = async () => 'different-session';
  assert.deepEqual(await createPath1Executions(deps).run(child, key, { ...input, skipped: false }), { ok: true });
  assert.deepEqual(calls[0], calls[1]);
});

test('a known pending execution resumes with GET and drops the confirmed text from storage', async () => {
  const { deps, jobs, calls } = setup();
  deps.post = async (route, body) => {
    calls.push(['POST', route, body]);
    return { id: 'e1', request_id: body.request_id, status: 'processing' };
  };
  await assert.rejects(createPath1Executions(deps).run(child, key, input), { pending: true });
  assert.deepEqual([...jobs.values()][0], { requestId: '1', sessionId: 'session-1', executionId: 'e1' });
  assert.deepEqual(await createPath1Executions(deps).run(child, key), { ok: true });
  assert.equal(calls.filter(([method]) => method === 'POST').length, 1);
  assert.deepEqual(calls.at(-1), ['GET', '/executions/e1']);
  assert.equal(jobs.size, 0);
});

test('terminal failure is restored and a deliberate retry obtains a new request ID', async () => {
  const { deps, calls } = setup();
  const send = deps.post;
  let fail = true;
  deps.post = async (...args) => {
    const ex = await send(...args);
    return fail ? { ...ex, status: 'failed', output: null, error: { message: 'Try again', code: 'GENERATION_FAILED' } } : ex;
  };
  await assert.rejects(createPath1Executions(deps).run(child, 'generation:SK1', { action: 'new_story', skill_id: 'SK1' }),
    { code: 'GENERATION_FAILED' });
  fail = false;
  const tracker = createPath1Executions(deps);
  await assert.rejects(tracker.run(child, 'generation:SK1'), { code: 'GENERATION_FAILED' });
  await tracker.run(child, 'generation:SK1', { action: 'new_story', skill_id: 'SK1' });
  assert.equal(calls.length, 2);
  assert.notEqual(calls[0][2].request_id, calls[1][2].request_id);
});

test('double taps share a submission and an account switch leaves the original request recoverable', async () => {
  const { deps, state, jobs } = setup();
  const send = deps.post;
  let unblock;
  const hold = new Promise((resolve) => { unblock = resolve; });
  deps.post = async (...args) => {
    await hold;
    return send(...args);
  };
  const tracker = createPath1Executions(deps);
  const first = tracker.run(child, key, input);
  assert.equal(first, tracker.run(child, key, input));
  while (!jobs.size) await new Promise((resolve) => setImmediate(resolve));
  state.account = 'other';
  state.version += 1;
  unblock();
  await assert.rejects(first, { pending: true });
  assert.equal(await tracker.pending(child, key), null);
  assert.equal(jobs.size, 1);
});

test('a failed durable write blocks submission and final save stays separate from submit', async () => {
  const { deps, calls } = setup();
  const save = deps.storage.save;
  deps.storage.save = async () => { throw new Error('Disk full'); };
  await assert.rejects(createPath1Executions(deps).run(child, key, input), /Disk full/);
  assert.equal(calls.length, 0);
  deps.storage.save = save;
  const tracker = createPath1Executions(deps);
  await tracker.run(child, key, input);
  await tracker.run(child, 'quiz-submit:3', { action: 'submit_assessment', assessment_id: 3 });
  assert.deepEqual(calls.map(([, , body]) => body.input.action), ['save_answer', 'submit_assessment']);
  assert.notEqual(calls[0][2].request_id, calls[1][2].request_id);
});
