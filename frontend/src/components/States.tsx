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
  const insights = [
    'AAAA is the largest holding at 100.00% of invested value.',
    '100.00% of the portfolio is cash.',
    "AAAA is today's largest position move at +$000,000,000.00.",
    '0 positions use stale market data.',
  ];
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
        <section className="panel chart-panel">
          <div className="section-heading-row">
            <div>
              <h2><span className="skeleton-text">Performance</span></h2>
              <p className="section-subtitle"><span className="skeleton-text">+0.00% portfolio · +0.00% SPY</span></p>
            </div>
            <div className="segmented-skeleton" />
          </div>
          <StatusLane />
          <div className="chart-stage">
            <div className="chart-skeleton" />
          </div>
        </section>

        <aside className="panel insight-panel">
          <h2><span className="skeleton-text">Insights</span></h2>
          <ul className="insight-list">
            {insights.map(line => <li key={line}><span className="skeleton-text">{line}</span></li>)}
          </ul>
          <div className="allocation-block">
            <h3><span className="skeleton-text">Allocation</span></h3>
            {Array.from({length: 6}, (_, index) => (
              <div className="allocation-row" key={index}>
                <span className="skeleton-text">AAAA</span>
                <span className="allocation-bar skeleton-bar" aria-hidden="true"><span style={{width: '100%'}} /></span>
                <strong className="skeleton-text">100.00%</strong>
              </div>
            ))}
          </div>
        </aside>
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
