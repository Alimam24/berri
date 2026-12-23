import assert from 'node:assert/strict';
import test from 'node:test';
import { api } from '../src/api.js';
import { createDrawingExecutions } from '../src/problem/execution.js';
import { drawingRatings } from '../src/problem/ratings.js';
import { nextSignal } from '../src/problem/signals.js';

test('submission outcomes use one, two or three stars and a fresh attempt preserves progression', async () => {
  const evaluations = [
    ['incorrect', 1, "Nice try! Let's give it another go!"],
    ['partially_correct', 2, "Great job! You're almost there!"],
    ['correct', 3, 'Amazing! You solved it!'],
  ];
  const current = { challenge: { id: 'PS-101', scene: 'PS-101' }, number: 1, total: 2, tries: 0 };
  const next = { finished: false, challenge: { id: 'PS-104', scene: 'PS-104' }, number: 2, total: 2, tries: 0 };
  let pending;
  let attempt = 0;
  let lastStrokes;
  const drawing = createDrawingExecutions({
    newId: () => `request-${attempt + 1}`,
    sessionFor: async () => 'session',
    storage: {
      load: async () => pending,
      save: async (_, job) => { pending = job; },
      clear: async () => { pending = null; },
    },
    post: async (_, body) => {
      const { action, challenge_id, strokes } = body.input;
      assert.equal(challenge_id, 'PS-101');
      if (action === 'complete_challenge') {
        assert.equal(strokes, undefined);
        return { id: 'completion', request_id: body.request_id, status: 'completed', output: { kind: 'solved', strokes: lastStrokes, next } };
      }
      attempt += 1;
      assert.equal(body.request_id, `request-${attempt}`);
      assert.deepEqual(strokes, [[[20, 30], [100 + attempt, 120]]]);
      lastStrokes = strokes;
      return {
        id: `evaluation-${attempt}`, request_id: body.request_id, status: 'completed',
        output: { outcome: evaluations[attempt - 1][0], tries: attempt, submission_id: attempt, promote_continue: false },
      };
    },
  });

  for (const [outcome, stars, copy] of evaluations) {
    const strokes = [[[20, 30], [101 + attempt, 120]]];
    const { output } = await drawing.run('child', { action: 'submit_drawing', current, strokes });
    assert.equal(output.outcome, outcome);
    const rating = drawingRatings[output.outcome];
    assert.equal(rating.stars, stars);
    assert.equal(`${rating.title} ${rating.message}`, copy);
  }
  const { output } = await drawing.run('child', { action: 'complete_challenge', current });
  assert.deepEqual(output.next, next);
  assert.deepEqual(output.strokes, lastStrokes);
});

test('completed level stars use the latest supported outcome from paginated Central results', async (t) => {
  const record = (challenge_id, outcome, activity = 'drawing_challenge') => ({ summary: { activity, challenge_id, outcome } });
  const first = [
    record('PS-101', 'partially_correct'),
    ...Array.from({ length: 99 }, (_, i) => record(`archived-${i}`, undefined)),
  ];
  const second = [record('PS-101', 'correct'), record('PS-104', 'incorrect'), record('PS-108', 'correct', 'story')];
  const offsets = [];
  t.mock.method(globalThis, 'fetch', async (url, opts) => {
    const { pathname, searchParams } = new URL(url);
    assert.equal(pathname, '/api/v1/children/child/results');
    assert.equal(searchParams.get('path'), 'path_2');
    assert.equal(opts.method, 'GET');
    const offset = Number(searchParams.get('offset'));
    offsets.push(offset);
    return Response.json({ total: 103, items: offset === 0 ? first : second });
  });

  assert.deepEqual({ ...await api.challengeOutcomes('child') }, { 'PS-101': 'partially_correct', 'PS-104': 'incorrect' });
  assert.deepEqual(offsets, [0, 100]);
});

test('the map selection is consumed once and belongs to the selected child', () => {
  nextSignal.request('child', 'PS-104');
  assert.equal(nextSignal.take('another child'), undefined);
  assert.equal(nextSignal.take('child'), 'PS-104');
  assert.equal(nextSignal.take('child'), undefined);

  nextSignal.request('child', null);
  assert.equal(nextSignal.take('child'), null);
});
