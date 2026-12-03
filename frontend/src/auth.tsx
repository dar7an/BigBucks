import {createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode} from 'react';
import {api, type User} from './api';

type AuthContextValue = {
  user: User | null;
  checked: boolean;
  error: string;
  passwordResetAvailable: boolean;
  signIn: (email: string, password: string) => Promise<void>;
  signUp: (email: string, password: string, displayName: string, startingCashCents: number) => Promise<void>;
  logout: () => Promise<void>;
  retryBootstrap: () => void;
  setUser: (user: User) => void;
  clearUser: () => void;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({children}: {children: ReactNode}) {
  const [user, setUserState] = useState<User | null>(null);
  const [checked, setChecked] = useState(false);
  const [error, setError] = useState('');
  const [passwordResetAvailable, setPasswordResetAvailable] = useState(false);
  const bootstrapRequest = useRef(0);

  const bootstrap = useCallback(() => {
    const requestId = ++bootstrapRequest.current;
    setChecked(false);
    setError('');
    return api.me()
      .then(result => {
        if (requestId !== bootstrapRequest.current) return;
        setUserState(result.user);
        setPasswordResetAvailable(result.password_reset_available);
        setError('');
      })
      .catch((err: unknown) => {
        if (requestId !== bootstrapRequest.current) return;
        setError(err instanceof Error ? err.message : 'Could not load your session.');
      })
      .finally(() => {
        if (requestId === bootstrapRequest.current) setChecked(true);
      });
  }, []);

  useEffect(() => {
    const initialBootstrap = window.setTimeout(() => void bootstrap(), 0);
    return () => window.clearTimeout(initialBootstrap);
  }, [bootstrap]);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      checked,
      error,
      passwordResetAvailable,
      async signIn(email, password) {
        const result = await api.login({email, password});
        setUserState(result.user);
        setError('');
      },
      async signUp(email, password, displayName, startingCashCents) {
        const result = await api.register({
          email,
          password,
          ...(displayName.trim() ? {display_name: displayName.trim()} : {}),
          starting_cash_cents: startingCashCents,
        });
        setUserState(result.user);
        setError('');
      },
      async logout() {
        await api.logout();
        setUserState(null);
      },
      retryBootstrap: () => void bootstrap(),
      setUser: setUserState,
      clearUser: () => setUserState(null),
    }),
    [user, checked, error, passwordResetAvailable, bootstrap],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) throw new Error('useAuth must be used inside AuthProvider');
  return value;
}
