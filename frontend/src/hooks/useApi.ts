import { useCallback, useEffect, useState, type DependencyList } from 'react';
import { ApiError } from '@/services/api';

/** Load something from the API when the inputs change. Stale answers from earlier inputs are ignored. */
export function useApi<T>(load: () => Promise<T>, deps: DependencyList) {
  const [state, setState] = useState<{ data: T | null; error: ApiError | null; loading: boolean }>({ data: null, error: null, loading: true });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let live = true;
    setState((s) => ({ ...s, loading: true, error: null }));
    load().then(
      (data) => { if (live) setState({ data, error: null, loading: false }); },
      (e: unknown) => { if (live) setState({ data: null, loading: false, error: e instanceof ApiError ? e : new ApiError(0, 'unknown', 'Something went wrong. Please try again.') }); },
    );
    return () => { live = false; };
  }, [...deps, attempt]); // eslint-disable-line react-hooks/exhaustive-deps
  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  return { ...state, notFound: state.error?.status === 404, retry };
}
