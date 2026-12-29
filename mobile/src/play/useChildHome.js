// Everything the child home and the sticker book show. Stories and drawings come from two
// services, so one can be missing while the other still works.
import { api } from '../api';
import { useLoad } from '../useLoad';
import { drafts, prefs } from '../storage';
import { stickersFor } from './stickers';

export function useChildHome(childId) {
  return useLoad(async () => {
    const [overview, stories, progress, avatar, childProgress, drawingDraft] = await Promise.allSettled([
      api.childOverview(childId), api.listStories(childId), api.challengeProgress(childId),
      prefs.avatar(childId), api.childProgress(childId), drafts.load(childId),
    ]);
    if (overview.status !== 'fulfilled') throw overview.reason;
    const storyList = stories.status === 'fulfilled' ? stories.value : null;
    const drawings = progress.status === 'fulfilled' ? progress.value : null;
    return {
      ...overview.value,
      stories: storyList,
      drawings,
      drawingDraft: drawingDraft.value ?? null,
      avatar: avatar.value || null,
      stickers: stickersFor(storyList, drawings, childProgress.value),
      someMissing: !storyList || !drawings || childProgress.status === 'rejected',
    };
  }, [childId], { reloadOnFocus: true });
}
