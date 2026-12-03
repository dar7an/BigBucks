import {Button as UiButton} from '@ui-sdk/react/button';
import type {ComponentProps, ReactNode} from 'react';

type ButtonProps = ComponentProps<typeof UiButton> & {
  variant?: 'primary' | 'secondary' | 'danger' | 'quiet';
};

export function Button({variant = 'primary', className = '', ...props}: ButtonProps) {
  return <UiButton className={`button button-${variant} ${className}`.trim()} {...props} />;
}

type BusyButtonProps = ButtonProps & {
  busy: boolean;
  pendingLabel: string;
  children: ReactNode;
};

export function BusyButton({busy, pendingLabel, children, disabled, ...props}: BusyButtonProps) {
  return (
    <Button data-busy={busy ? 'true' : undefined} disabled={disabled || busy} {...props}>
      <span className="button-labels" aria-hidden="true">
        <span data-active={busy ? undefined : true}>{children}</span>
        <span data-active={busy ? true : undefined}>{pendingLabel}</span>
      </span>
      <span className="sr-only">{busy ? pendingLabel : children}</span>
    </Button>
  );
}
