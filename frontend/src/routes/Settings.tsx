import {useState, type FormEvent} from 'react';
import {
  AlertDialog,
  AlertDialogBackdrop,
  AlertDialogClose,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogTitle,
  AlertDialogTrigger,
} from '@ui-sdk/react/alert-dialog';
import {api} from '../api';
import {useAuth} from '../auth';
import {usePortfolio} from '../portfolio';
import {Button} from '../components/Button';
import {FormMessage, PasswordField, TextField} from '../components/Fields';
import {PageHeader} from '../components/States';
import {cents, formatDollarsInput, parseDollarsToCents} from '../lib/format';

const MIN_STARTING_CASH_CENTS = 100_000;
const MAX_STARTING_CASH_CENTS = 1_000_000_000;

export function SettingsPage() {
  const {user, setUser, clearUser} = useAuth();
  const portfolioQuery = usePortfolio();

  const [displayName, setDisplayName] = useState(user?.display_name || '');
  const [profileState, setProfileState] = useState<{kind: 'error' | 'success'; text: string} | null>(null);
  const [profileBusy, setProfileBusy] = useState(false);

  const [emailPassword, setEmailPassword] = useState('');
  const [newEmail, setNewEmail] = useState(user?.email || '');
  const [emailState, setEmailState] = useState<{kind: 'error' | 'success'; text: string} | null>(null);
  const [emailBusy, setEmailBusy] = useState(false);

  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [passwordState, setPasswordState] = useState<{kind: 'error' | 'success'; text: string} | null>(null);
  const [passwordBusy, setPasswordBusy] = useState(false);

  const [resetOpen, setResetOpen] = useState(false);
  const [resetCashInput, setResetCashInput] = useState(user ? formatDollarsInput(user.starting_cash_cents) : '100000.00');
  const [resetState, setResetState] = useState<{kind: 'error' | 'success'; text: string} | null>(null);
  const [resetBusy, setResetBusy] = useState(false);

  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deletePassword, setDeletePassword] = useState('');
  const [deleteError, setDeleteError] = useState('');
  const [deleteBusy, setDeleteBusy] = useState(false);

  if (!user) return null;

  async function saveProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setProfileBusy(true);
    setProfileState(null);
    try {
      const result = await api.updateProfile(displayName.trim());
      setUser(result.user);
      setProfileState({kind: 'success', text: 'Profile updated.'});
    } catch (error) {
      setProfileState({kind: 'error', text: error instanceof Error ? error.message : 'Profile could not be updated.'});
    } finally {
      setProfileBusy(false);
    }
  }

  async function saveEmail(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setEmailBusy(true);
    setEmailState(null);
    try {
      const result = await api.changeEmail(emailPassword, newEmail.trim());
      setUser(result.user);
      setEmailPassword('');
      setEmailState({kind: 'success', text: 'Email updated.'});
    } catch (error) {
      setEmailState({kind: 'error', text: error instanceof Error ? error.message : 'Email could not be updated.'});
    } finally {
      setEmailBusy(false);
    }
  }

  async function savePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (newPassword.length < 10) {
      setPasswordState({kind: 'error', text: 'Use a new password with at least 10 characters.'});
      return;
    }
    setPasswordBusy(true);
    setPasswordState(null);
    try {
      await api.changePassword(currentPassword, newPassword);
      setCurrentPassword('');
      setNewPassword('');
      setPasswordState({kind: 'success', text: 'Password updated. Other sessions were signed out.'});
    } catch (error) {
      setPasswordState({kind: 'error', text: error instanceof Error ? error.message : 'Password could not be updated.'});
    } finally {
      setPasswordBusy(false);
    }
  }

  async function resetPortfolio() {
    const startingCash = parseDollarsToCents(resetCashInput);
    if (!startingCash || startingCash < MIN_STARTING_CASH_CENTS || startingCash > MAX_STARTING_CASH_CENTS) {
      setResetState({kind: 'error', text: 'Starting cash must be between $1,000.00 and $10,000,000.00.'});
      return;
    }
    setResetBusy(true);
    setResetState(null);
    try {
      const result = await api.resetPortfolio(startingCash);
      setUser(result.user);
      portfolioQuery.reload();
      setResetState({kind: 'success', text: `Portfolio reset with ${cents(startingCash)}.`});
    } catch (error) {
      setResetState({kind: 'error', text: error instanceof Error ? error.message : 'Portfolio could not be reset.'});
    } finally {
      setResetBusy(false);
    }
  }

  async function deleteAccount() {
    if (!deletePassword) {
      setDeleteError('Enter your current password to delete the account.');
      return;
    }
    setDeleteBusy(true);
    setDeleteError('');
    try {
      await api.deleteAccount(deletePassword);
      clearUser();
    } catch (error) {
      setDeleteError(error instanceof Error ? error.message : 'Account could not be deleted.');
    } finally {
      setDeleteBusy(false);
    }
  }

  return (
    <>
      <PageHeader eyebrow="SETTINGS" title="Account" meta={user.email} />
      <div className="settings-column">
        <section className="settings-section" aria-labelledby="profile-settings">
          <h2 id="profile-settings">Profile</h2>
          <form className="settings-form" onSubmit={saveProfile} noValidate>
            <TextField label="Display name" name="display-name" autoComplete="name" value={displayName} onValueChange={setDisplayName} disabled={profileBusy} />
            {profileState && <FormMessage kind={profileState.kind}>{profileState.text}</FormMessage>}
            <Button type="submit" disabled={profileBusy}>{profileBusy ? 'Saving…' : 'Save profile'}</Button>
          </form>
        </section>

        <section className="settings-section" aria-labelledby="email-settings">
          <h2 id="email-settings">Email</h2>
          <form className="settings-form" onSubmit={saveEmail} noValidate>
            <TextField label="New email" name="new-email" type="email" inputMode="email" autoComplete="email" value={newEmail} onValueChange={setNewEmail} required disabled={emailBusy} />
            <PasswordField label="Current password" name="email-current-password" autoComplete="current-password" value={emailPassword} onValueChange={setEmailPassword} required disabled={emailBusy} />
            {emailState && <FormMessage kind={emailState.kind}>{emailState.text}</FormMessage>}
            <Button type="submit" disabled={emailBusy}>{emailBusy ? 'Updating…' : 'Update email'}</Button>
          </form>
        </section>

        <section className="settings-section" aria-labelledby="security-settings">
          <h2 id="security-settings">Security</h2>
          <form className="settings-form" onSubmit={savePassword} noValidate>
            <PasswordField label="Current password" name="current-password" autoComplete="current-password" value={currentPassword} onValueChange={setCurrentPassword} required disabled={passwordBusy} />
            <PasswordField label="New password" name="new-password" autoComplete="new-password" value={newPassword} onValueChange={setNewPassword} required disabled={passwordBusy} description="At least 10 characters." />
            {passwordState && <FormMessage kind={passwordState.kind}>{passwordState.text}</FormMessage>}
            <Button type="submit" disabled={passwordBusy}>{passwordBusy ? 'Updating…' : 'Change password'}</Button>
          </form>
        </section>

        <section className="settings-section" aria-labelledby="portfolio-settings">
          <h2 id="portfolio-settings">Portfolio</h2>
          <p className="settings-copy">Resetting starts a new practice portfolio. Prior ledger rows remain in your full account export.</p>
          {resetState && <FormMessage kind={resetState.kind}>{resetState.text}</FormMessage>}
          <AlertDialog
            open={resetOpen}
            onOpenChange={(open, details) => {
              setResetOpen(open);
              if (!open && details.returnValue === 'confirm') void resetPortfolio();
            }}
          >
            <AlertDialogTrigger className="button button-secondary">Reset portfolio</AlertDialogTrigger>
            <AlertDialogBackdrop />
            <AlertDialogContent>
              <AlertDialogTitle>Reset portfolio?</AlertDialogTitle>
              <AlertDialogDescription>
                Current positions and cash are replaced by one new starting cash deposit.
              </AlertDialogDescription>
              <TextField label="Starting cash" name="reset-starting-cash" inputMode="decimal" value={resetCashInput} onValueChange={setResetCashInput} required description="Between $1,000.00 and $10,000,000.00." />
              <div className="button-row dialog-actions">
                <AlertDialogClose className="button button-secondary">Cancel</AlertDialogClose>
                <AlertDialogClose className="button button-primary" value="confirm">Reset portfolio</AlertDialogClose>
              </div>
            </AlertDialogContent>
          </AlertDialog>
          {resetBusy && <p className="plain-state" role="status">Resetting portfolio.</p>}
        </section>

        <section className="settings-section" aria-labelledby="export-settings">
          <h2 id="export-settings">Export data</h2>
          <p className="settings-copy">Download your profile, current positions, and full ledger across all portfolio resets as JSON.</p>
          <a className="button button-secondary export-link" href="/api/v2/account/export" download>Export account data</a>
        </section>

        <section className="settings-section danger-section" aria-labelledby="delete-settings">
          <h2 id="delete-settings">Delete account</h2>
          <p className="settings-copy">Deleting your account permanently removes your profile, positions, ledger, and sessions.</p>
          {deleteError && <FormMessage kind="error">{deleteError}</FormMessage>}
          <AlertDialog
            open={deleteOpen}
            onOpenChange={(open, details) => {
              setDeleteOpen(open);
              if (!open && details.returnValue === 'confirm') void deleteAccount();
            }}
          >
            <AlertDialogTrigger className="button button-danger">Delete account</AlertDialogTrigger>
            <AlertDialogBackdrop />
            <AlertDialogContent>
              <AlertDialogTitle>Delete your account?</AlertDialogTitle>
              <AlertDialogDescription>This cannot be undone. Export your data first if you need a copy.</AlertDialogDescription>
              <PasswordField label="Current password" name="delete-current-password" autoComplete="current-password" value={deletePassword} onValueChange={setDeletePassword} required />
              <div className="button-row dialog-actions">
                <AlertDialogClose className="button button-secondary">Cancel</AlertDialogClose>
                <AlertDialogClose className="button button-danger" value="confirm">Delete forever</AlertDialogClose>
              </div>
            </AlertDialogContent>
          </AlertDialog>
          {deleteBusy && <p className="plain-state" role="status">Deleting account.</p>}
        </section>
      </div>
    </>
  );
}
