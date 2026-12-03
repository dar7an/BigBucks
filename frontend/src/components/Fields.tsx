import {Field, FieldDescription, FieldError, FieldLabel} from '@ui-sdk/react/field';
import {Input} from '@ui-sdk/react/input';
import {PasswordInput, PasswordInputControl, PasswordInputToggle} from '@ui-sdk/react/password-input';
import type {ReactNode} from 'react';

type ValidationMessages = Partial<Record<'valueMissing' | 'typeMismatch' | 'patternMismatch' | 'tooShort', string>>;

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
  minLength?: number;
  pattern?: string;
  validationMessages?: ValidationMessages;
  onBlur?: () => void;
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
  minLength,
  pattern,
  validationMessages,
  onBlur,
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
        minLength={minLength}
        pattern={pattern}
        onBlur={onBlur}
      />
      {description && <FieldDescription>{description}</FieldDescription>}
      {error ? (
        <FieldError match>{error}</FieldError>
      ) : (
        <>
          <FieldError match="valueMissing">{validationMessages?.valueMissing ?? `Enter ${label.toLowerCase()}.`}</FieldError>
          <FieldError match="typeMismatch">{validationMessages?.typeMismatch ?? `Enter a valid ${label.toLowerCase()}.`}</FieldError>
          <FieldError match="patternMismatch">{validationMessages?.patternMismatch ?? validationMessages?.typeMismatch ?? `Enter a valid ${label.toLowerCase()}.`}</FieldError>
          <FieldError match="tooShort">{validationMessages?.tooShort ?? `Use a longer ${label.toLowerCase()}.`}</FieldError>
        </>
      )}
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
  minLength,
  validationMessages,
  onBlur,
}: PasswordFieldProps) {
  return (
    <Field name={name} invalid={error ? true : undefined} disabled={disabled}>
      <FieldLabel>{label}</FieldLabel>
      <PasswordInput value={value} onValueChange={onValueChange} autoComplete={autoComplete} required={required}>
        <PasswordInputControl placeholder={placeholder} minLength={minLength} onBlur={onBlur} />
        <PasswordInputToggle>
          {state => (
            <>
              {state.visible ? 'Hide' : 'Show'}{' '}<span className="sr-only">password</span>
            </>
          )}
        </PasswordInputToggle>
      </PasswordInput>
      {description && <FieldDescription>{description}</FieldDescription>}
      {error ? (
        <FieldError match>{error}</FieldError>
      ) : (
        <>
          <FieldError match="valueMissing">{validationMessages?.valueMissing ?? `Enter ${label.toLowerCase()}.`}</FieldError>
          <FieldError match="tooShort">{validationMessages?.tooShort ?? `Use a longer ${label.toLowerCase()}.`}</FieldError>
        </>
      )}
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
