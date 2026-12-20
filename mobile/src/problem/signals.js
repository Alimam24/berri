// Lets the Progress screen tell the challenge flow "go to the next challenge"
// when the child taps Next Challenge there and returns.
const pending = {};

export const nextSignal = {
  request: (childId) => {
    pending[String(childId)] = true;
  },
  take: (childId) => {
    const had = !!pending[String(childId)];
    delete pending[String(childId)];
    return had;
  },
};
