import { useCallback, useRef, useState } from 'react';
import { useFocusEffect } from 'expo-router';

export function useOperation() {
  const focused = useRef(false);
  const running = useRef(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  useFocusEffect(useCallback(() => {
    focused.current = true;
    return () => { focused.current = false; };
  }, []));

  const run = useCallback(async (work) => {
    if (running.current) return;
    running.current = true;
    setBusy(true);
    setError(null);
    try {
      await work(() => focused.current);
    } catch (failure) {
      if (focused.current) setError(failure);
    } finally {
      running.current = false;
      if (focused.current) setBusy(false);
    }
  }, []);

  // A screen may return while the operation it started is still completing.
  useFocusEffect(useCallback(() => {
    setBusy(running.current);
  }, []));

  return { run, busy, error };
}
