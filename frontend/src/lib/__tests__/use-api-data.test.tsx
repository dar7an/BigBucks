import {act, render, screen} from '@testing-library/react';
import {describe, expect, test} from 'vitest';
import {useApiData} from '../use-api-data';

function Harness({loader, resetKey}: {loader: () => Promise<string>; resetKey?: string}) {
  const query = useApiData(loader, resetKey);
  return (
    <div>
      <span data-testid="data">{query.data ?? 'none'}</span>
      <span data-testid="loading">{String(query.loading)}</span>
      <span data-testid="refreshing">{String(query.refreshing)}</span>
    </div>
  );
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (error: Error) => void;
  const promise = new Promise<T>((res, rej) => { resolve = res; reject = rej; });
  return {promise, resolve, reject};
}

describe('useApiData', () => {
  test('retains prior successful data while a loader change refreshes', async () => {
    const first = deferred<string>();
    const second = deferred<string>();
    const firstLoader = () => first.promise;
    const secondLoader = () => second.promise;
    const view = render(<Harness loader={firstLoader} />);

    expect(screen.getByTestId('loading')).toHaveTextContent('true');
    await act(async () => first.resolve('first'));
    expect(screen.getByTestId('data')).toHaveTextContent('first');
    expect(screen.getByTestId('loading')).toHaveTextContent('false');

    view.rerender(<Harness loader={secondLoader} />);
    expect(screen.getByTestId('data')).toHaveTextContent('first');
    expect(screen.getByTestId('loading')).toHaveTextContent('false');
    expect(screen.getByTestId('refreshing')).toHaveTextContent('true');

    await act(async () => second.resolve('second'));
    expect(screen.getByTestId('data')).toHaveTextContent('second');
    expect(screen.getByTestId('refreshing')).toHaveTextContent('false');
  });

  test('reset keys prevent prior data from another identity being shown', async () => {
    const first = deferred<string>();
    const second = deferred<string>();
    const firstLoader = () => first.promise;
    const secondLoader = () => second.promise;
    const view = render(<Harness loader={firstLoader} resetKey="AAPL" />);
    await act(async () => first.resolve('apple'));

    view.rerender(<Harness loader={secondLoader} resetKey="MSFT" />);
    expect(screen.getByTestId('data')).toHaveTextContent('none');
    expect(screen.getByTestId('loading')).toHaveTextContent('true');
  });
});
