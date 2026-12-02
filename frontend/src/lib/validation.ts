export const emailPattern = String.raw`[^\s@]+@[^\s@]+\.[^\s@]+`;

export const emailValidationMessages = {
  valueMissing: 'Enter an email address like name@example.com.',
  typeMismatch: 'Enter an email address like name@example.com.',
  patternMismatch: 'Enter an email address like name@example.com.',
};

export const passwordValidationMessages = {
  valueMissing: 'Enter your password.',
  tooShort: 'Use a password with at least 10 characters.',
};
