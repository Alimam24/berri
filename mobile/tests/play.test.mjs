import assert from 'node:assert/strict';
import { access, readFile } from 'node:fs/promises';
import test from 'node:test';
import { addTranscript, percent } from '../src/path1/text.js';
import { newMeasuredStickerFor, newStickerFor, stickersFor, subskillOf } from '../src/play/stickers.js';

const row = (id, component, status = 'answered', skill = 'SK1') => ({ id, skill_id: skill, component: component && { id: component }, status });

test('a finished story gives the sticker of its own subskill, once', () => {
  const full = { id: 2, skill: { id: 'SK2' }, component: { id: 'C3' }, status: 'answered' };
  assert.equal(subskillOf(full), 'SK2-C3');
  assert.equal(newStickerFor(full, [row(2, 'C3', 'answered', 'SK2'), row(1, 'C3')]), 'SK2-C3');
  assert.equal(newStickerFor(full, [row(1, 'C3', 'answered', 'SK2')]), null);
  assert.equal(newStickerFor(full, [row(1, 'C3', 'reading', 'SK2')]), 'SK2-C3');
});

test('a story without a component never gets a guessed sticker', () => {
  assert.equal(newStickerFor({ ...row(1, null) }, []), null);
  assert.equal(stickersFor([row(1, null)], null).earned, 0);
});

test('Central objective history awards story stickers without component fields on story rows', () => {
  const progress = (c1, c2) => ({ paths: [{ path: 'path_1', objectives: [
    { objective: 'skill.sk1_c1', history_count: c1 },
    { objective: 'skill.sk1_c2', history_count: c2 },
  ] }] });
  const story = row(1, null);
  assert.equal(stickersFor([story], null, progress(1, 1)).earned, 0);
  assert.equal(newMeasuredStickerFor(story, progress(1, 1), progress(2, 1)), 'SK1-C1');
  assert.equal(newMeasuredStickerFor(story, progress(2, 1), progress(3, 1)), null);
  assert.equal(newMeasuredStickerFor(story, progress(1, 1), progress(2, 2)), null);
  assert.equal(stickersFor([story], null, progress(2, 1)).earned, 1);
});

test('the book has six story stickers and one for each of the five drawings', () => {
  const items = ['PS-101', 'PS-104', 'PS-108', 'PS-111', 'PS-112'].map((id, i) => ({ id, status: i ? 'coming_up' : 'done' }));
  const book = stickersFor([row(1, 'C1'), row(2, 'C1'), row(3, 'C2', 'reading')], { items });
  assert.deepEqual([book.story.length, book.drawing.map((s) => s.id), book.earned, book.total],
    [6, ['well', 'sheep', 'car', 'river', 'apple'], 2, 11]);
  assert.equal(stickersFor(null, null).total, 11);
});

test('recorded words follow typed words, and recording again replaces only the last recording', () => {
  const once = addTranscript('My idea.', null, 'Hold one side.');
  assert.equal(once, 'My idea. Hold one side.');
  assert.equal(addTranscript(once, 'Hold one side.', 'Ask first.'), 'My idea. Ask first.');
  assert.equal(addTranscript('My idea. Hold it.', 'Hold one side.', 'Ask first.'), 'My idea. Hold it. Ask first.');
  assert.equal(addTranscript('a'.repeat(995), null, 'long words').length, 1000);
});

test('zero percent is a result, a missing value is not assessed', () => {
  assert.deepEqual([percent(0), percent(null), percent(undefined), percent(66.7)], [0, null, null, 67]);
});

test('every sound exists and keeps the chosen pen and eraser loudness', async () => {
  const source = await readFile(new URL('../src/play/sound.js', import.meta.url), 'utf8');
  const files = [...source.matchAll(/assets\/sounds\/(\w+\.wav)/g)].map((m) => m[1]);
  assert.equal(files.length, 9);
  await Promise.all(files.map((file) => access(new URL(`../assets/sounds/${file}`, import.meta.url))));
  assert.match(source, /pen: 0\.1, erase: 0\.3/);
});
