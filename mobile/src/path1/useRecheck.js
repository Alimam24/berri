// While an evaluation is still running on the server, look again every few seconds by itself.
// It only follows work that was already sent. The same request ID is used, so nothing is sent twice.
import { useCallback, useRef } from 'react';
import { useFocusEffect } from 'expo-router';

export function useRecheck(waiting, check, every = 5000) {
  const latest = useRef(check);
  latest.current = check;
  useFocusEffect(useCallback(() => {
    if (!waiting) return undefined;
    const timer = setInterval(() => latest.current(), every);
    return () => clearInterval(timer);
  }, [waiting, every]));
}
