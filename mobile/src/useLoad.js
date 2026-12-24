import { useCallback, useEffect, useRef, useState } from 'react';
import { useFocusEffect } from 'expo-router';

// Loads data from the API and keeps loading / error state.
// reloadOnFocus: load again every time the screen comes back into view.
export function useLoad(loader, deps = [], { reloadOnFocus = false } = {}) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);
  const alive = useRef(true);
  const first = useRef(true);

  const reload = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await loader();
      if (alive.current) setData(result);
    } catch (e) {
      if (alive.current) setError(e);
    } finally {
      if (alive.current) setLoading(false);
    }
  }, deps);

  useEffect(() => {
    alive.current = true;
    if (!reloadOnFocus) reload();
    return () => {
      alive.current = false;
    };
  }, [reload]);

  useFocusEffect(
    useCallback(() => {
      if (reloadOnFocus) {
        alive.current = true;
        // first focus shows the spinner; later focuses refresh quietly
        if (first.current) {
          first.current = false;
          reload();
        } else {
          loader().then((r) => {
            if (!alive.current) return;
            setData(r);
            setError(null);
          }).catch((e) => alive.current && setError(e)); // the old data stays on screen
        }
      }
    }, [reload, reloadOnFocus])
  );

  return { data, setData, error, loading, reload };
}
