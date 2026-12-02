import {Button as UiButton} from '@ui-sdk/react/button';
import type {ComponentProps} from 'react';

type ButtonProps = ComponentProps<typeof UiButton> & {
  variant?: 'primary' | 'secondary' | 'danger' | 'quiet';
};

export function Button({variant = 'primary', className = '', ...props}: ButtonProps) {
  return <UiButton className={`button button-${variant} ${className}`.trim()} {...props} />;
}
