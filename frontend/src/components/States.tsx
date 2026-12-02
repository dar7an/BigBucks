import type {ReactNode} from 'react';
import {Button} from './Button';

export function PageHeader({eyebrow, title, meta, actions}: {eyebrow: string; title: string; meta?: ReactNode; actions?: ReactNode}) {
  return (
    <header className="page-header">
      <div>
        <p className="eyebrow">{eyebrow}</p>
        <div className="page-title-row">
          <h1>{title}</h1>
          {meta && <p className="page-meta">{meta}</p>}
        </div>
      </div>
      {actions && <div className="page-actions">{actions}</div>}
    </header>
  );
}

export function LoadingBlock({lines = 3}: {lines?: number}) {
  return (
    <div className="loading-block" aria-label="Loading" role="status">
      {Array.from({length: lines}, (_, index) => (
        <span className="skeleton" key={index} />
      ))}
      <span className="sr-only">Loading.</span>
    </div>
  );
}

export function ErrorBlock({error, onRetry}: {error: Error; onRetry?: () => void}) {
  return (
    <div className="state-block" role="alert">
      <p>{error.message}</p>
      {onRetry && (
        <Button variant="secondary" onClick={onRetry}>
          Retry
        </Button>
      )}
    </div>
  );
}

export function EmptyBlock({children, action}: {children: ReactNode; action?: ReactNode}) {
  return (
    <div className="state-block">
      <p>{children}</p>
      {action}
    </div>
  );
}

export function StaleNote({children}: {children: ReactNode}) {
  return <p className="stale-note" role="status">{children}</p>;
}
