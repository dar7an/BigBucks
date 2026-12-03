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



export function AuthSkeleton() {
  return (
    <main className="auth-shell" role="status" aria-label="Loading sign in">
      <span className="sr-only">Loading sign in.</span>
      <div className="auth-column" aria-hidden="true">
        <div className="skeleton-wordmark auth-skeleton-wordmark" />
        <div className="skeleton-auth-title" />
        <div className="skeleton-auth-field" />
        <div className="skeleton-auth-field" />
        <div className="skeleton-auth-button" />
      </div>
    </main>
  );
}

export function AppSkeleton() {
  return (
    <div className="app-shell skeleton-shell" role="status">
      <span className="sr-only">Loading BigBucks.</span>
      <header className="topbar" aria-hidden="true">
        <div className="topbar-inner skeleton-topbar">
          <span className="skeleton-wordmark" />
          <span className="skeleton-nav" />
          <span className="skeleton-nav" />
          <span className="skeleton-nav short" />
        </div>
      </header>
      <main className="page-shell" aria-hidden="true">
        <div className="skeleton-page-heading" />
        <OverviewContentSkeleton />
      </main>
    </div>
  );
}

export function OverviewContentSkeleton() {
  const kpis = [
    ['Portfolio value', '$000,000.00', null],
    ['Cash', '$000,000.00', null],
    ['Day P&L', '+$0.00', null],
    ['Total P&L', '+$0.00 ', '0.00%'],
  ] as const;
  return (
    <div role="status" aria-label="Loading portfolio">
      <span className="sr-only">Loading portfolio.</span>
      <div className="kpi-strip skeleton-kpi-strip" aria-hidden="true">
        {kpis.map(([label, value, small]) => (
          <div className="kpi" key={label}>
            <span className="skeleton-kpi-label">{label}</span>
            <strong className={`skeleton-kpi-value${label === 'Total P&L' ? ' kpi-total-value' : ''}`}>{value}{small && <small>{small}</small>}</strong>
          </div>
        ))}
      </div>
      <StatusLane />
      <div className="overview-grid" aria-hidden="true">
        <div className="chart-skeleton" />
        <div className="rail-skeleton insight-skeleton" />
      </div>
      <div className="table-skeleton skeleton-positions" aria-hidden="true" />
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

export function StatusLane({children}: {children?: ReactNode}) {
  return <div className="status-lane">{children}</div>;
}

export function StatusError({error, onRetry}: {error: Error; onRetry?: () => void}) {
  return (
    <div className="status-message status-error" role="alert">
      <span className="status-text">{error.message}</span>
      {onRetry && <button type="button" className="status-action" onClick={onRetry}>Retry</button>}
    </div>
  );
}

export function PendingNote({children}: {children: ReactNode}) {
  return <p className="status-message status-pending" role="status">{children}</p>;
}

export function StaleNote({children}: {children: ReactNode}) {
  return <p className="status-message status-warning" role="status">{children}</p>;
}
