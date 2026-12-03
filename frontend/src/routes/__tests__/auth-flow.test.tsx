import {render, screen, waitFor} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {MemoryRouter} from 'react-router';
import {beforeEach, describe, expect, test, vi} from 'vitest';
import {ApiError, api} from '../../api';
import App from '../../App';
import {AuthProvider} from '../../auth';
import {SignInPage, SignUpPage} from '../Auth';

let me: ReturnType<typeof vi.spyOn>;
let login: ReturnType<typeof vi.spyOn>;
let register: ReturnType<typeof vi.spyOn>;

function renderSignIn() {
  return render(
    <MemoryRouter initialEntries={["/signin"]}>
      <AuthProvider>
        <SignInPage />
      </AuthProvider>
    </MemoryRouter>,
  );
}

function renderSignUp() {
  return render(
    <MemoryRouter initialEntries={["/signup"]}>
      <AuthProvider>
        <SignUpPage />
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe('authentication routes', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    me = vi.spyOn(api, 'me');
    login = vi.spyOn(api, 'login');
    register = vi.spyOn(api, 'register');
    me.mockResolvedValue({user: null, csrf_token: 'csrf', password_reset_available: true});
    window.history.replaceState(null, '', '/');
  });

  test('surfaces an initial bootstrap failure distinctly and retries it', async () => {
    const user = userEvent.setup();
    me.mockRejectedValueOnce(new Error('Network unavailable'));
    me.mockResolvedValueOnce({user: null, csrf_token: 'csrf', password_reset_available: true});
    render(<App />);

    expect(await screen.findByRole('alert')).toHaveTextContent('Could not check your session. Network unavailable');
    expect(screen.queryByRole('link', {name: 'BIGBUCKS'})).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', {name: 'Retry'}));
    await waitFor(() => expect(me).toHaveBeenCalledTimes(2));
    expect(await screen.findByRole('heading', {name: 'Sign in'})).toBeInTheDocument();
  });

  test('shows sign-in credentials errors at the sign-in form', async () => {
    const user = userEvent.setup();
    login.mockRejectedValueOnce(new ApiError('Incorrect email or password.', 401, 'invalid_credentials'));
    renderSignIn();

    await user.type(screen.getByLabelText('Email'), 'ada@example.com');
    await user.type(screen.getByLabelText('Password'), 'correct-password');
    await user.click(screen.getByRole('button', {name: 'Sign in'}));

    expect(await screen.findByRole('alert')).toHaveTextContent('Incorrect email or password.');
    expect(login).toHaveBeenCalledWith({email: 'ada@example.com', password: 'correct-password'});
  });

  test('maps email-taken signup errors to the email field', async () => {
    const user = userEvent.setup();
    register.mockRejectedValueOnce(new ApiError('An account already uses this email.', 409, 'email_taken'));
    renderSignUp();

    await user.type(screen.getByLabelText('Email'), 'taken@example.com');
    await user.type(screen.getByLabelText('Password'), 'correct-password');
    await user.click(screen.getByRole('button', {name: 'Create account'}));

    expect(await screen.findByText('An account already uses this email.')).toBeInTheDocument();
    await waitFor(() => expect(screen.getByLabelText('Email')).toHaveFocus());
    expect(register).toHaveBeenCalledWith(expect.objectContaining({email: 'taken@example.com', starting_cash_cents: 10_000_000}));
  });

  test('maps stable password validation errors to the password field', async () => {
    const user = userEvent.setup();
    register.mockRejectedValueOnce(new ApiError('Use at least 10 characters.', 400, 'invalid_password', 'password'));
    renderSignUp();

    await user.type(screen.getByLabelText('Email'), 'ada@example.com');
    await user.type(screen.getByLabelText('Password'), 'short');
    await user.click(screen.getByRole('button', {name: 'Create account'}));

    expect(await screen.findByText('Use at least 10 characters.')).toBeInTheDocument();
    await waitFor(() => expect(screen.getByLabelText('Password')).toHaveFocus());
  });
});
