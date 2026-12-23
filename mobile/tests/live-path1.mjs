// Opt in against the same isolated Compose project as Central's live Path 1 test.
import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';

const url = process.env.BERRI_PATH1_LIVE_URL;
assert.match(url || '', /^http:\/\/127\.0\.0\.1:\d+\/?$/);
process.env.EXPO_PUBLIC_API_URL = url;
const { API_URL, api, setPath1Storage, setTokens } = await import('../src/api.js');
const jobs = new Map();
setPath1Storage({
  load: async (key) => jobs.get(key),
  save: async (key, job) => { jobs.set(key, structuredClone(job)); },
  clear: async (key) => { jobs.delete(key); },
});

const login = await api.signup(randomUUID() + '@example.com', randomUUID());
setTokens({ accessToken: login.access_token, refreshToken: login.refresh_token, userId: login.user.id });
const child = (await api.createChild('Synthetic mobile learner')).id;

async function run(key, input) {
  try {
    return await api.path1Run(child, key, input);
  } catch (error) {
    if (!error.pending) throw error;
    return await api.path1Run(child, key);
  }
}

try {
  assert.equal(API_URL, url.replace(/\/$/, ''));
  const quiz = await run('start:SK2', { action: 'start_assessment', skill_id: 'SK2' });
  const activity = { assessment_id: quiz.id, question_id: quiz.questions[0].id };
  const wav = await api.listen(child, activity, 'question');
  assert.equal(Buffer.from(wav).subarray(0, 4).toString(), 'RIFF');
  const draft = await api.transcribe(child, activity, wav, 'audio/wav');
  assert.ok(draft.text.trim());
  for (const [i, question] of quiz.questions.entries()) {
    await run('quiz-save:' + quiz.id, {
      action: 'save_answer', assessment_id: quiz.id, question_id: question.id,
      text: i === 0 ? draft.text.trim().slice(0, 1000) : '', skipped: i !== 0,
    });
  }
  assert.equal((await api.getAssessment(child, quiz.id)).current_question_index, null);
  await run('quiz-submit:' + quiz.id, { action: 'submit_assessment', assessment_id: quiz.id });
  const report = await api.report(child);
  assert.deepEqual(report.skills.map((skill) => skill.id), ['SK1', 'SK2']);
  assert.equal(report.skills[0].components.C1, null);
  assert.equal(report.skills[1].components.C1, 0);
  const story = await run('generation:SK2', { action: 'new_story', skill_id: 'SK2' });
  assert.ok(story.story && story.question);
  await run('story:' + story.id, { action: 'story_progress', story_id: story.id });
  assert.equal((await api.getStory(child, story.id)).status, 'reading');
  await run('story:' + story.id, { action: 'story_answer', story_id: story.id, text: draft.text.trim().slice(0, 1000) });
  assert.equal((await api.getStory(child, story.id)).evaluation_status, 'scored');
  assert.equal(jobs.size, 0);
  console.log('PASS: mobile API client quiz, binary audio, story evaluation and parent report against Central.');
} finally {
  await api.deleteChild(child);
  await api.logout();
}
