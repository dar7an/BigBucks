import {Field, FieldDescription, FieldError, FieldLabel} from '@ui-sdk/react/field';
import {Input} from '@ui-sdk/react/input';
import {PasswordInput, PasswordInputControl, PasswordInputToggle} from '@ui-sdk/react/password-input';
import type {ReactNode} from 'react';

type TextFieldProps = {
  label: string;
  name: string;
  value: string;
  onValueChange: (value: string) => void;
  type?: string;
  placeholder?: string;
  autoComplete?: string;
  inputMode?: 'text' | 'email' | 'numeric' | 'decimal';
  required?: boolean;
  disabled?: boolean;
  error?: string;
  description?: ReactNode;
};

export function TextField({
  label,
  name,
  value,
  onValueChange,
  type = 'text',
  placeholder,
  autoComplete,
  inputMode,
  required,
  disabled,
  error,
  description,
}: TextFieldProps) {
  return (
    <Field name={name} invalid={error ? true : undefined} disabled={disabled}>
      <FieldLabel>{label}</FieldLabel>
      <Input
        value={value}
        onValueChange={onValueChange}
        type={type}
        placeholder={placeholder}
        autoComplete={autoComplete}
        inputMode={inputMode}
        required={required}
      />
      {description && <FieldDescription>{description}</FieldDescription>}
      {error && <FieldError match>{error}</FieldError>}
    </Field>
  );
}

type PasswordFieldProps = Omit<TextFieldProps, 'type' | 'inputMode'> & {
  autoComplete?: 'current-password' | 'new-password';
};

export function PasswordField({
  label,
  name,
  value,
  onValueChange,
  placeholder,
  autoComplete = 'current-password',
  required,
  disabled,
  error,
  description,
}: PasswordFieldProps) {
  return (
    <Field name={name} invalid={error ? true : undefined} disabled={disabled}>
      <FieldLabel>{label}</FieldLabel>
      <PasswordInput value={value} onValueChange={onValueChange} autoComplete={autoComplete} required={required}>
        <PasswordInputControl placeholder={placeholder} />
        <PasswordInputToggle aria-label="Show password">
          {state => (state.visible ? 'Hide' : 'Show')}
        </PasswordInputToggle>
      </PasswordInput>
      {description && <FieldDescription>{description}</FieldDescription>}
      {error && <FieldError match>{error}</FieldError>}
    </Field>
  );
}

export function FormMessage({kind, children}: {kind: 'error' | 'success' | 'info'; children: ReactNode}) {
  return (
    <p className={`form-message form-message-${kind}`} role={kind === 'error' ? 'alert' : 'status'}>
      {children}
    </p>
  );
}
