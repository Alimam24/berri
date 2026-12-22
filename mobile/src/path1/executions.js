// Central owns session and execution state. Persist only what is needed to resume one operation.
export class Path1ExecutionError extends Error {
  constructor(message, { pending = false, code = 'failed' } = {}) {
    super(message);
    this.pending = pending;
    this.code = code;
  }
}

const pending = () => new Path1ExecutionError('This work is still pending. You can leave and check again.', { pending: true });
const inProgress = (ex) => ex.status === 'accepted' || ex.status === 'processing';

export function createPath1Executions({ post, get, sessionFor, storage, newId, wait, identity, pollLimit = 12 }) {
  const active = new Map();

  function context(child, operation) {
    const user = identity();
    if (!user.account) throw new Path1ExecutionError('Please log in again.');
    return {
      key: JSON.stringify([user.account, child, operation]),
      check() {
        if (identity().version !== user.version) throw pending();
      },
    };
  }

  async function execute(child, ctx, input) {
    let job = await storage.load(ctx.key);
    ctx.check();
    if (job?.failure && !input) throw new Path1ExecutionError(job.failure.message, job.failure);
    if (!job || job.failure) {
      if (!input) return null;
      job = { input, requestId: newId(), sessionId: await sessionFor(child, false) };
      ctx.check();
      await storage.save(ctx.key, job);
    }
    try {
      let ex;
      ctx.check();
      if (job.executionId) {
        ex = await get('/executions/' + job.executionId);
      } else {
        const dispatch = () => post('/sessions/' + job.sessionId + '/executions', {
          request_id: job.requestId, input: job.input,
        });
        try {
          ex = await dispatch();
        } catch (error) {
          // This specific response is produced before Central accepts a new request.
          // A replay Central already saw is handled even if the original session is inactive.
          if (error.code !== 'CONFLICT' || error.message !== 'Start a new session first.' || error.details?.execution_id) {
            throw error;
          }
          ctx.check();
          const sessionId = await sessionFor(child, true);
          ctx.check();
          job = { ...job, sessionId };
          await storage.save(ctx.key, job);
          ctx.check();
          ex = await dispatch();
        }
        ctx.check();
        if (!ex?.id || ex.request_id !== job.requestId) throw pending();
        // Once Central has the request, only the IDs are needed locally.
        const accepted = { requestId: job.requestId, sessionId: job.sessionId, executionId: ex.id };
        await storage.save(ctx.key, accepted);
        job = accepted;
      }
      for (let i = 0; ex && inProgress(ex) && i < pollLimit; i += 1) {
        await wait(Math.min(2500, 600 * 2 ** i));
        ctx.check();
        ex = await get('/executions/' + job.executionId);
      }
      ctx.check();
      if (ex?.id !== job.executionId || ex.request_id !== job.requestId || inProgress(ex)) throw pending();
      if (ex.status === 'failed') {
        const failure = {
          code: ex.error?.details?.path_error_code || ex.error?.code || 'failed',
          message: ex.error?.message || 'This activity could not finish. Try again.',
        };
        await storage.save(ctx.key, { failure });
        throw new Path1ExecutionError(failure.message, failure);
      }
      if (ex.status !== 'completed' || !ex.output) throw pending();
      await storage.clear(ctx.key);
      ctx.check();
      return ex.output;
    } catch (error) {
      ctx.check();
      if (error instanceof Path1ExecutionError) throw error;
      if (job.executionId || !error.status || error.status === 401 || error.status >= 500 || error.details?.retryable) {
        throw pending();
      }
      // A definite rejection never accepted this operation. Keep the screen's draft.
      await storage.clear(ctx.key);
      throw error;
    }
  }

  return {
    async pending(child, operation) {
      const ctx = context(child, operation);
      const job = await storage.load(ctx.key);
      ctx.check();
      return job ? (job.failure ? 'failed' : 'pending') : null;
    },
    run(child, operation, input) {
      const ctx = context(child, operation);
      if (!active.has(ctx.key)) {
        active.set(ctx.key, execute(child, ctx, input).finally(() => active.delete(ctx.key)));
      }
      return active.get(ctx.key);
    },
  };
}
