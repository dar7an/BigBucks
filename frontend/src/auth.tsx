import {createContext, useContext, useEffect, useMemo, useState, type ReactNode} from 'react';
import {api, type User} from './api';

type AuthContextValue = {
  user: User | null;
  checked: boolean;
  error: string;
  passwordResetAvailable: boolean;
  signIn: (email: string, password: string) => Promise<void>;
  signUp: (email: string, password: string, displayName: string, startingCashCents: number) => Promise<void>;
  logout: () => Promise<void>;
  setUser: (user: User) => void;
  clearUser: () => void;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({children}: {children: ReactNode}) {
  const [user, setUserState] = useState<User | null>(null);
  const [checked, setChecked] = useState(false);
  const [error, setError] = useState('');
  const [passwordResetAvailable, setPasswordResetAvailable] = useState(false);

  useEffect(() => {
    let active = true;
    api.me()
      .then(result => {
        if (!active) return;
        setUserState(result.user);
        setPasswordResetAvailable(result.password_reset_available);
        setError('');
      })
      .catch((err: unknown) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : 'Could not load your session.');
      })
      .finally(() => {
        if (active) setChecked(true);
      });
    return () => {
      active = false;
    };
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      checked,
      error,
      passwordResetAvailable,
      async signIn(email, password) {
        const result = await api.login({email, password});
        setUserState(result.user);
      },
      async signUp(email, password, displayName, startingCashCents) {
        const result = await api.register({
          email,
          password,
          ...(displayName.trim() ? {display_name: displayName.trim()} : {}),
          starting_cash_cents: startingCashCents,
        });
        setUserState(result.user);
      },
      async logout() {
        await api.logout();
        setUserState(null);
      },
      setUser: setUserState,
      clearUser: () => setUserState(null),
    }),
    [user, checked, error, passwordResetAvailable],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) throw new Error('useAuth must be used inside AuthProvider');
  return value;
}
