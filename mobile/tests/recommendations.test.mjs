import test from 'node:test';
import assert from 'node:assert/strict';
import { api, API_URL, setTokens } from '../src/api.js';

test('parent recommendation workflow sends age, generation and feedback through Central', async () => {
  const calls = [];
  const original = global.fetch;
  global.fetch = async (url, options) => {
    const body = options.body === undefined ? undefined : JSON.parse(options.body);
    calls.push({ url: new URL(url), method: options.method, body, auth: options.headers.Authorization });
    const data = options.method === 'PATCH'
      ? { id: 'child', display_name: 'Synthetic', relationship: 'owner', age_years: body.age_years }
      : { completed: true, request_id: 'request', state: 'completed' };
    return new Response(JSON.stringify(data));
  };
  setTokens({ accessToken: 'parent-token', refreshToken: 'refresh-token' });
  try {
    assert.equal((await api.updateChildAge('child', 10)).ageYears, 10);
    const generateId = api.newRequestId();
    const idPattern = /^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/;
    assert.match(generateId, idPattern);
    await api.generateRecommendations('child', generateId);
    await api.generateRecommendations('child', generateId);
    await api.recommendationHistory('child', 10, 20);
    await api.recommendationBatch('child', 'request');
    const submission = {
      submission_id: api.newRequestId(), completed: true,
      feedback: { usefulness_rating: 5, child_engagement_rating: 4, comments: null },
    };
    await api.completeRecommendation('child', 'item', submission);
    assert.deepEqual(calls.map(({ method, url }) => [method, url.pathname + url.search]), [
      ['PATCH', '/api/v1/children/child'],
      ['POST', '/api/v1/children/child/recommendation-requests'],
      ['POST', '/api/v1/children/child/recommendation-requests'],
      ['GET', '/api/v1/children/child/recommendation-requests?limit=10&offset=20'],
      ['GET', '/api/v1/children/child/recommendation-requests/request'],
      ['POST', '/api/v1/children/child/recommendations/item/completion-feedback'],
    ]);
    assert.ok(calls.every(({ url, auth }) =>
      url.origin === (process.env.EXPO_PUBLIC_API_PROXY_URL || API_URL) && auth === 'Bearer parent-token'));
    assert.deepEqual(calls[0].body, { age_years: 10 });
    assert.deepEqual(calls[1].body, { client_request_id: generateId, top_k: 5 });
    assert.deepEqual(calls[2].body, calls[1].body);
    assert.deepEqual(calls[5].body, submission);
  } finally {
    global.fetch = original;
    setTokens(null);
  }
});
