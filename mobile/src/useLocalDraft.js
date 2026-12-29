import { useEffect, useRef, useState } from 'react';
import { activityDrafts } from './storage';

export function useLocalDraft(key, initial) {
  const current = useRef(null);
  const [view, setView] = useState(null);
  useEffect(() => {
    if (!key) return;
    const entry = { key, value: initial, ready: false, status: null };
    current.current = entry;
    const loaded = (value, status) => {
      if (current.current !== entry) return;
      Object.assign(entry, { value, ready: true, status });
      setView({ ...entry });
    };
    activityDrafts.load(key).then(
      (value) => loaded(value ?? initial, value === null ? null : 'saved'),
      () => loaded(initial, 'error'),
    );
    return () => { if (current.current === entry) current.current = null; };
  }, [key, initial]);

  const write = async (entry, value, discard = false) => {
    const revision = Symbol();
    Object.assign(entry, { value, status: 'saving', revision });
    setView({ ...entry });
    let ok = false;
    try {
      await (discard ? activityDrafts.clear(key) : activityDrafts.save(key, value));
      ok = true;
    } catch {
      // The editor keeps its current input so the user can retry.
    }
    if (current.current === entry && entry.revision === revision) {
      entry.status = ok ? (discard ? null : 'saved') : 'error';
      setView({ ...entry });
    }
    return ok;
  };

  const entry = () => current.current?.key === key && current.current.ready ? current.current : null;
  const visible = view?.key === key ? view : null;
  return {
    value: visible?.value ?? initial,
    ready: !!visible?.ready,
    status: visible?.status,
    update(next) {
      const active = entry();
      if (active) return write(active, typeof next === 'function' ? next(active.value) : next);
    },
    async save() {
      const active = entry();
      return !!active && write(active, active.value);
    },
    async discard() {
      const active = entry();
      return !!active && write(active, active.value, true);
    },
  };
}
