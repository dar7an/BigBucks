import {useId, type ReactNode} from 'react';

export function TableScroll({label, children}: {label: string; children: ReactNode}) {
  const hintId = useId();
  return (
    <>
      <p className="table-scroll-hint" id={hintId}>Scroll horizontally for all columns.</p>
      <div className="table-scroll" role="region" aria-label={`${label}, horizontally scrollable`} aria-describedby={hintId} tabIndex={0}>
        {children}
      </div>
    </>
  );
}
