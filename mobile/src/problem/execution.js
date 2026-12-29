export class DrawingExecutionError extends Error {
  constructor(message, code, pending = false) {
    super(message);
    this.code = code;
    this.pending = pending;
  }
}

export const OUTCOMES = Object.freeze(['correct', 'partially_correct', 'incorrect']);
export const isDrawingOutcome = (value) => OUTCOMES.includes(value);

export function worksheetId(challenge) {
  const scenes = ['PS-101', 'PS-104', 'PS-108', 'PS-111', 'PS-112'];
  return challenge && scenes.includes(challenge.id) && challenge.scene === challenge.id ? challenge.id : null;
}

export function drawingInput(challenge, strokes) {
  if (!worksheetId(challenge)) {
    throw new DrawingExecutionError('This worksheet is unavailable.', 'worksheet_unavailable');
  }
  let count = 0;
  if (!Array.isArray(strokes) || strokes.length > 600) {
    throw new DrawingExecutionError('This drawing has too many lines. Erase a few and try again.', 'bad_strokes');
  }
  const points = strokes.map((line) => {
    if (!Array.isArray(line) || (count += line.length) > 30000) {
      throw new DrawingExecutionError('This drawing has too many points. Erase a few lines and try again.', 'bad_strokes');
    }
    return line.map((point) => {
      if (!Array.isArray(point) || point.length !== 2 || !point.every(Number.isFinite)) {
        throw new DrawingExecutionError('This drawing could not be read.', 'bad_strokes');
      }
      return point.map((value, axis) => Math.round(Math.min(axis ? 300 : 400, Math.max(0, value)) * 10) / 10);
    });
  });
  return { action: 'submit_drawing', challenge_id: challenge.id, strokes: points };
}

export function createDrawingExecutions({ post, get, sessionFor, storage, newId, wait, pollLimit = 12 }) {
  const active = new Map();
  const unfinished = ['accepted', 'processing'];
  const waiting = () => new DrawingExecutionError('Your drawing is still being checked. Check the result again soon.', 'pending', true);

  const jobKey = (childId, replayId) => replayId ? JSON.stringify([childId, replayId]) : childId;

  async function execute(childId, options, replayId, key) {
    let job = await storage.load(key);
    if (!job) {
      if (!options) throw new DrawingExecutionError('There is no drawing to check.', 'missing_execution');
      const { current, strokes, action } = options;
      const challenge = current?.challenge;
      if (!worksheetId(challenge)) throw new DrawingExecutionError('This worksheet is unavailable.', 'worksheet_unavailable');
      if (replayId && (challenge.id !== replayId || action !== 'submit_drawing')) {
        throw new DrawingExecutionError('Open this replay from the challenge map.', 'invalid_replay');
      }
      const input = action === 'complete_challenge'
        ? { action, challenge_id: challenge.id }
        : drawingInput(challenge, strokes);
      if (replayId) input.replay = true;
      job = { current, input, requestId: newId(), sessionId: await sessionFor(childId, false) };
      await storage.save(key, job);
    }
    let dispatching = !job.executionId;
    try {
      const dispatch = () => post(`/sessions/${job.sessionId}/executions`, {
        request_id: job.requestId, challenge_id: `p2.${job.input.challenge_id}`, input: job.input,
      });
      let execution;
      if (dispatching) {
        try {
          execution = await dispatch();
        } catch (error) {
          // Central rejects an inactive session before dispatch. A previously dispatched replay
          // is returned even after session expiry, so this specific conflict can renew the session.
          if (error.code !== 'CONFLICT' || error.message !== 'Start a new session first.' || error.details?.execution_id) throw error;
          job = { ...job, sessionId: await sessionFor(childId, true) };
          await storage.save(key, job);
          execution = await dispatch();
        }
        if (!execution?.id || execution.request_id !== job.requestId) throw waiting();
        job = { ...job, executionId: execution.id };
        await storage.save(key, job);
        dispatching = false;
      } else {
        execution = await get(`/executions/${job.executionId}`);
      }
      for (let i = 0; i < pollLimit && unfinished.includes(execution?.status); i += 1) {
        await wait(Math.min(2000, 500 * 2 ** i));
        execution = await get(`/executions/${job.executionId}`);
      }
      if (execution?.id !== job.executionId || execution.request_id !== job.requestId) throw waiting();
      if (unfinished.includes(execution.status) || (execution.status === 'completed' && !execution.output)) throw waiting();
      if (execution.status === 'failed') {
        throw new DrawingExecutionError(execution.error?.message || 'The drawing could not be checked.',
          execution.error?.details?.path_error_code || execution.error?.code || 'failed');
      }
      if (execution.status !== 'completed') throw waiting();
      const output = execution.output;
      const valid = job.input.action === 'submit_drawing'
        ? isDrawingOutcome(output.outcome) && Number.isInteger(output.tries) && output.tries > 0
          && Number.isInteger(output.submission_id) && output.submission_id > 0 && typeof output.promote_continue === 'boolean'
        : ['effort', 'solved'].includes(output.kind) && Array.isArray(output.strokes)
          && typeof output.next?.finished === 'boolean';
      if (!valid) throw new DrawingExecutionError('Berri returned an unsupported drawing result.', 'unsupported_result');
      await storage.clear(key);
      return { job, output };
    } catch (error) {
      const mayBePending = error.pending || error.offline || error.status === 401
        || error.details?.retryable || error.status >= 500 || (dispatching && !error.status && !(error instanceof DrawingExecutionError));
      if (mayBePending) {
        error.pending = true;
      } else {
        await storage.clear(key);
      }
      throw error;
    }
  }

  return {
    pending: (childId, replayId) => storage.load(jobKey(childId, replayId)),
    run(childId, options, replayId) {
      const key = jobKey(childId, replayId);
      if (!active.has(key)) {
        active.set(key, execute(childId, options, replayId, key).finally(() => active.delete(key)));
      }
      return active.get(key);
    },
  };
}
