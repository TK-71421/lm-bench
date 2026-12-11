/**
 * useApi(path): GET a backend path and keep the result, the same pattern ModelsPage
 * writes out by hand (effect + AbortController + `ignore` flag + derived `loading`),
 * packaged as a reusable hook so the other pages don't repeat it.
 *
 *   const { data, error, loading, reload } = useApi('/arena/leaderboard');
 *
 * - path === null means "don't fetch yet" (e.g. nothing selected).
 * - reload() fetches the same path again (after a save, a vote, a finished run).
 * - While a new request is in flight, `data` keeps the previous result, so charts and
 *   tables don't flash empty; `loading` tells you a newer one is on the way.
 */
import { useCallback, useEffect, useState } from 'react';
import { api } from '../api/client.js';

export function useApi(path) {
  const [reloadCount, setReloadCount] = useState(0);
  const [result, setResult] = useState({ key: null, data: null, error: null });

  // One string that changes whenever we need a fresh request.
  const key = path == null ? null : `${path}#${reloadCount}`;

  useEffect(() => {
    if (path == null) return undefined;
    const controller = new AbortController();
    let ignore = false; // a slow, older response must never overwrite a newer one
    api
      .get(path, { signal: controller.signal })
      .then((data) => {
        if (!ignore) setResult({ key, data, error: null });
      })
      .catch((error) => {
        if (ignore || error.name === 'AbortError') return;
        setResult((prev) => ({ key, data: prev.data, error }));
      });
    return () => {
      ignore = true;
      controller.abort();
    };
  }, [path, key]);

  const reload = useCallback(() => setReloadCount((n) => n + 1), []);

  // Derived, not stored: we're loading if the last finished request was for another key.
  const loading = key != null && result.key !== key;
  return { data: result.data, error: loading ? null : result.error, loading, reload };
}
