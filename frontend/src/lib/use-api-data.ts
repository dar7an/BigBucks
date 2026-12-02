import {useEffect, useState} from 'react';

export type ApiData<T> = {
  data: T | null;
  error: Error | null;
  loading: boolean;
  reload: () => void;
};

type SettledRequest<T> = {
  loader: () => Promise<T>;
  version: number;
  data: T | null;
  error: Error | null;
};

export function useApiData<T>(loader: () => Promise<T>): ApiData<T> {
  const [settled, setSettled] = useState<SettledRequest<T> | null>(null);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let active = true;
    loader()
      .then(result => {
        if (active) setSettled({loader, version, data: result, error: null});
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
  }, [loader, version]);

  const sameLoader = settled?.loader === loader;
  const current = sameLoader && settled?.version === version ? settled : null;
  return {
    data: sameLoader ? settled?.data ?? null : null,
    error: current?.error ?? null,
    loading: current === null,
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
