import {useState, type FormEvent, type ReactNode} from 'react';
import {Link, Navigate, useLocation, useNavigate, useSearchParams} from 'react-router';
import {useAuth} from '../auth';
import {api} from '../api';
import {Button} from '../components/Button';
import {FormMessage, PasswordField, TextField} from '../components/Fields';
import {Segmented} from '../components/Segmented';
import {cents} from '../lib/format';

const startingCashOptions = [
  {value: '1000000', label: '$10K'},
  {value: '10000000', label: '$100K'},
  {value: '100000000', label: '$1M'},
];

function AuthFrame({heading, children, footer}: {heading: string; children: ReactNode; footer: ReactNode}) {
  return (
    <main className="auth-shell">
      <div className="auth-column">
        <Link to="/signin" className="wordmark auth-wordmark">BIGBUCKS</Link>
        <h1>{heading}</h1>
        {children}
        <div className="auth-rule" />
        <div className="auth-footer">{footer}</div>
      </div>
    </main>
  );
}

function validEmail(email: string) {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email);
}

export function SignInPage() {
  const {user, signIn, passwordResetAvailable} = useAuth();
  const location = useLocation();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const from = (location.state as {from?: string} | null)?.from || '/';

  if (user) return <Navigate to={from} replace />;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError('');
    if (!validEmail(email)) {
      setError('Enter an email address like name@example.com.');
      return;
    }
    if (!password) {
      setError('Enter your password.');
      return;
    }
    setBusy(true);
    try {
      await signIn(email.trim(), password);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not sign in.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthFrame
      heading="Sign in"
      footer={<span>New to BigBucks? <Link to="/signup">Create an account</Link></span>}
    >
      <form className="auth-form" onSubmit={submit} noValidate>
        <TextField label="Email" name="email" type="email" inputMode="email" autoComplete="email" value={email} onValueChange={setEmail} required disabled={busy} />
        <PasswordField label="Password" name="password" autoComplete="current-password" value={password} onValueChange={setPassword} required disabled={busy} />
        {error && <FormMessage kind="error">{error}</FormMessage>}
        <Button type="submit" className="full-width" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</Button>
      </form>
      {passwordResetAvailable && <p className="auth-small"><Link to="/reset-password">Forgot your password?</Link></p>}
    </AuthFrame>
  );
}

export function SignUpPage() {
  const {user, signUp} = useAuth();
  const [displayName, setDisplayName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [startingCash, setStartingCash] = useState('10000000');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to="/" replace />;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError('');
    if (!validEmail(email)) {
      setError('Enter an email address like name@example.com.');
      return;
    }
    if (password.length < 10) {
      setError('Use a password with at least 10 characters.');
      return;
    }
    setBusy(true);
    try {
      await signUp(email.trim(), password, displayName, Number(startingCash));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not create the account.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthFrame
      heading="Create your account"
      footer={<span>Already have an account? <Link to="/signin">Sign in</Link></span>}
    >
      <form className="auth-form" onSubmit={submit} noValidate>
        <TextField label="Display name" name="display-name" autoComplete="name" value={displayName} onValueChange={setDisplayName} disabled={busy} description="Optional." />
        <TextField label="Email" name="email" type="email" inputMode="email" autoComplete="email" value={email} onValueChange={setEmail} required disabled={busy} />
        <PasswordField label="Password" name="new-password" autoComplete="new-password" value={password} onValueChange={setPassword} required disabled={busy} description="At least 10 characters." />
        <div className="choice-field">
          <span className="control-label">Starting cash</span>
          <Segmented label="Starting cash" value={startingCash} onValueChange={setStartingCash} options={startingCashOptions} disabled={busy} />
          <p className="field-note">Your practice portfolio starts with {cents(Number(startingCash))}.</p>
        </div>
        {error && <FormMessage kind="error">{error}</FormMessage>}
        <Button type="submit" className="full-width" disabled={busy}>{busy ? 'Creating account…' : 'Create account'}</Button>
      </form>
    </AuthFrame>
  );
}

export function ResetPasswordPage() {
  const {user, passwordResetAvailable} = useAuth();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const token = params.get('token') || '';
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to="/settings" replace />;

  async function requestReset(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError('');
    setMessage('');
    if (!validEmail(email)) {
      setError('Enter an email address like name@example.com.');
      return;
    }
    setBusy(true);
    try {
      await api.requestPasswordReset(email.trim());
      setMessage('If that account exists, a reset link has been sent.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not request a reset link.');
    } finally {
      setBusy(false);
    }
  }

  async function confirmReset(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError('');
    setMessage('');
    if (password.length < 10) {
      setError('Use a password with at least 10 characters.');
      return;
    }
    setBusy(true);
    try {
      await api.confirmPasswordReset(token, password);
      setMessage('Password updated. Sign in with the new password.');
      window.setTimeout(() => navigate('/signin'), 900);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not reset the password.');
    } finally {
      setBusy(false);
    }
  }

  if (!passwordResetAvailable && !token) {
    return (
      <AuthFrame heading="Reset password" footer={<Link to="/signin">Back to sign in</Link>}>
        <FormMessage kind="error">Password reset by email is not available.</FormMessage>
      </AuthFrame>
    );
  }

  return (
    <AuthFrame heading={token ? 'Choose a new password' : 'Reset password'} footer={<Link to="/signin">Back to sign in</Link>}>
      <form className="auth-form" onSubmit={token ? confirmReset : requestReset} noValidate>
        {token ? (
          <PasswordField label="New password" name="new-password" autoComplete="new-password" value={password} onValueChange={setPassword} required disabled={busy} description="At least 10 characters." />
        ) : (
          <TextField label="Email" name="email" type="email" inputMode="email" autoComplete="email" value={email} onValueChange={setEmail} required disabled={busy} />
        )}
        {error && <FormMessage kind="error">{error}</FormMessage>}
        {message && <FormMessage kind="success">{message}</FormMessage>}
        <Button type="submit" className="full-width" disabled={busy}>{token ? 'Update password' : 'Send reset link'}</Button>
      </form>
    </AuthFrame>
  );
}
