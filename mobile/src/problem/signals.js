// Pass the selected level back when the map opened from the drawing flow.
const pending = new Map();

export const nextSignal = {
  request: (childId, challengeId) => {
    pending.set(String(childId), challengeId);
  },
  take: (childId) => {
    const challengeId = pending.get(String(childId));
    pending.delete(String(childId));
    return challengeId;
  },
};
