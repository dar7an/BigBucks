import {useEffect, useState} from 'react';

export type ApiData<T> = {
  data: T | null;
  error: Error | null;
  loading: boolean;
  refreshing: boolean;
  reload: () => void;
};

type SettledRequest<T> = {
  loader: () => Promise<T>;
  version: number;
  data: T | null;
  error: Error | null;
};

type RetainedData<T> = {
  resetKey: unknown;
  data: T;
};

export function useApiData<T>(loader: () => Promise<T>, resetKey?: unknown): ApiData<T> {
  const [settled, setSettled] = useState<SettledRequest<T> | null>(null);
  const [retained, setRetained] = useState<RetainedData<T> | null>(null);
  const [version, setVersion] = useState(0);
  const previousData = retained && retained.resetKey === resetKey ? retained.data : null;

  useEffect(() => {
    let active = true;
    loader()
      .then(result => {
        if (!active) return;
        setRetained({resetKey, data: result});
        setSettled({loader, version, data: result, error: null});
      })
      .catch((err: unknown) => {
        if (active) {
          setSettled({
            loader,
            version,
            data: null,
            error: err instanceof Error ? err : new Error('Request failed.'),
          });
        }
      });
    return () => {
      active = false;
    };
  }, [loader, version, resetKey]);

  const sameLoader = settled?.loader === loader;
  const current = sameLoader && settled?.version === version ? settled : null;
  const data = sameLoader ? settled?.data ?? previousData : previousData;
  return {
    data,
    error: current?.error ?? null,
    loading: current === null && data === null,
    refreshing: current === null && data !== null,
    reload: () => setVersion(currentVersion => currentVersion + 1),
  };
}

export function useDebouncedValue<T>(value: T, delayMs: number): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timeout = window.setTimeout(() => setDebounced(value), delayMs);
    return () => window.clearTimeout(timeout);
  }, [value, delayMs]);
  return debounced;
}
