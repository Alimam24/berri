// Small text rules for Path 1, kept apart from the screens so they can be tested.

// The six subskills. C1 means something different in each skill, so always look up skill + component.
export const COMPONENTS = {
  SK1: {
    C1: 'Recognizing Different Perspectives',
    C2: 'Acceptance of Different Opinions',
    C3: 'Respectful Listening and Disagreement',
  },
  SK2: {
    C1: 'Working Toward a Shared Goal',
    C2: 'Doing One’s Part',
    C3: 'Helping and Encouraging Teammates',
  },
};
export const CODES = ['C1', 'C2', 'C3'];

// 0 is a real result. Only a missing value means "Not assessed".
export const percent = (value) => (value === null || value === undefined ? null : Math.round(value));

export const MAX_ANSWER = 1000;

// New recorded words go after what the child already typed. Recording again replaces only the
// last recording, and only if the child has not changed it since.
export function addTranscript(text, last, words) {
  const kept = last && text.endsWith(last) ? text.slice(0, -last.length) : text;
  const start = kept.trimEnd();
  return (start ? start + ' ' + words : words).slice(0, MAX_ANSWER);
}

export const wordCount = (text) => text.trim().split(/\s+/).filter(Boolean).length;

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
export function shortDate(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? '' : `${date.getDate()} ${MONTHS[date.getMonth()]}`;
}
