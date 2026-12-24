// Which stickers a child has. Worked out from data the app already loads: nothing new is stored.
// Six story stickers, one for each subskill, and one for each drawing challenge.
// A sticker means "finished", never "correct": a drawing challenge that ends in "Great effort!" counts too.

// C1 means something different in each skill, so an id is always skill + component.
export const SUBSKILLS = ['SK1-C1', 'SK1-C2', 'SK1-C3', 'SK2-C1', 'SK2-C2', 'SK2-C3'];

// The team's five drawing challenges and the sticker each one gives.
const DRAWING = { 'PS-101': 'well', 'PS-104': 'sheep', 'PS-108': 'car', 'PS-111': 'river', 'PS-112': 'apple' };
export const drawingSticker = (challengeId) => DRAWING[challengeId] || challengeId;

// The subskill a story practises, from story.component = { id: 'C3' }. Works for a full story and for
// a row of the story list. Stories made before Path 1 sent the component give null and no sticker:
// never guess it from the text, the order of the stories or the report's percentages.
export function subskillOf(story) {
  const id = `${story?.skill?.id || story?.skill_id}-${story?.component?.id}`;
  return SUBSKILLS.includes(id) ? id : null;
}

// The sticker this finished story has just earned, or null when an earlier story already gave it.
export function newStickerFor(story, stories) {
  const id = subskillOf(story);
  const before = stories.some((s) => s.id !== story.id && s.status === 'answered' && subskillOf(s) === id);
  return id && !before ? id : null;
}

// Central records the quiz measurement first, then one measurement per scored story
// for the story's subskill. History counts work even when StoryView omits the component.
export function measuredStoryStickers(childProgress) {
  const path = childProgress?.paths?.find(({ path }) => path === 'path_1');
  const recorded = new Set((path?.objectives || [])
    .filter(({ history_count }) => history_count > 1)
    .map(({ objective }) => objective));
  return SUBSKILLS.filter((id) => recorded.has('skill.' + id.toLowerCase().replace('-', '_')));
}

export function newMeasuredStickerFor(story, before, after) {
  if (!before || !after) return null;
  const skill = story.skill?.id || story.skill_id;
  const previous = measuredStoryStickers(before);
  const earned = measuredStoryStickers(after).filter((id) => id.startsWith(skill + '-') && !previous.includes(id));
  return earned.length === 1 ? earned[0] : null;
}

// stories: api.listStories(childId)     progress: api.challengeProgress(childId)
export function stickersFor(stories, progress, childProgress) {
  const finished = new Set(measuredStoryStickers(childProgress));
  for (const story of stories || []) {
    if (story.status === 'answered') finished.add(subskillOf(story));
  }
  const story = SUBSKILLS.map((id) => ({ id, skillId: id.slice(0, 3), earned: finished.has(id) }));
  const items = progress?.items || Object.keys(DRAWING).map((id) => ({ id }));
  const drawing = items.map((item) => ({ id: drawingSticker(item.id), earned: item.status === 'done' }));
  const all = [...story, ...drawing];
  return { story, drawing, earned: all.filter((s) => s.earned).length, total: all.length };
}
