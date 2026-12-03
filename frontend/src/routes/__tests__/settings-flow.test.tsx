import {act, render, screen, waitFor, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {MemoryRouter} from 'react-router';
import {beforeEach, describe, expect, test, vi} from 'vitest';
import {ApiError, api} from '../../api';
import {AuthProvider} from '../../auth';
import {PortfolioProvider} from '../../portfolio';
import {makePortfolio, makeUser} from '../../test/api-fixtures';
import {SettingsPage} from '../Settings';

function renderSettings() {
  return render(
    <MemoryRouter>
      <AuthProvider>
        <PortfolioProvider>
          <SettingsPage />
        </PortfolioProvider>
      </AuthProvider>
    </MemoryRouter>,
  );
}

function deferred<T>() {
  let resolve!: (value: T | PromiseLike<T>) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((promiseResolve, promiseReject) => {
    resolve = promiseResolve;
    reject = promiseReject;
  });
  return {promise, resolve, reject};
}

describe('settings route behavior', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(api, 'me').mockResolvedValue({user: makeUser(), csrf_token: 'csrf', password_reset_available: true});
    vi.spyOn(api, 'portfolio').mockResolvedValue(makePortfolio());
  });

  test.each([
    {dialogKind: 'reset', activation: 'enter'},
    {dialogKind: 'reset', activation: 'click'},
    {dialogKind: 'delete', activation: 'enter'},
    {dialogKind: 'delete', activation: 'click'},
  ] as const)('uses the pending close lifecycle for $dialogKind $activation activation', async ({dialogKind, activation}) => {
    const user = userEvent.setup();
    renderSettings();
    await screen.findByRole('heading', {name: 'Account'});

    const resetPending = deferred<Awaited<ReturnType<typeof api.resetPortfolio>>>();
    const deletePending = deferred<Awaited<ReturnType<typeof api.deleteAccount>>>();
    const resetPortfolio = vi.spyOn(api, 'resetPortfolio').mockReturnValue(resetPending.promise);
    const deleteAccount = vi.spyOn(api, 'deleteAccount').mockReturnValue(deletePending.promise);

    let input: HTMLElement;
    let confirm: HTMLElement;
    let cancel: HTMLElement;
    let actionSpy: typeof resetPortfolio | typeof deleteAccount;
    let complete: () => void;

    if (dialogKind === 'reset') {
      await user.click(screen.getByRole('button', {name: 'Reset portfolio'}));
      const dialog = await screen.findByRole('alertdialog');
      input = within(dialog).getByLabelText('Starting cash');
      confirm = within(dialog).getByRole('button', {name: 'Reset portfolio'});
      cancel = within(dialog).getByRole('button', {name: 'Cancel'});
      actionSpy = resetPortfolio;
      complete = () => resetPending.resolve({user: makeUser(), portfolio: makePortfolio()});
    } else {
      await user.click(screen.getByRole('button', {name: 'Delete account'}));
      const dialog = await screen.findByRole('alertdialog');
      input = within(dialog).getByLabelText('Current password');
      await user.type(input, 'correct-password');
      confirm = within(dialog).getByRole('button', {name: 'Delete forever'});
      cancel = within(dialog).getByRole('button', {name: 'Cancel'});
      actionSpy = deleteAccount;
      complete = () => deletePending.resolve({ok: true});
    }

    expect(confirm).toHaveAttribute('type', 'submit');
    if (activation === 'enter') {
      input.focus();
      await user.keyboard('{Enter}');
    } else {
      await user.click(confirm);
    }

    await waitFor(() => expect(confirm).toHaveAttribute('data-pending'));
    expect(confirm).toHaveAttribute('aria-busy', 'true');
    expect(confirm).toHaveAttribute('aria-disabled', 'true');
    expect(cancel).toHaveAttribute('aria-disabled', 'true');
    expect(actionSpy).toHaveBeenCalledTimes(1);

    await user.keyboard('{Escape}');
    await act(async () => Promise.resolve());
    expect(screen.getByRole('alertdialog')).toBeInTheDocument();
    expect(confirm).toHaveAttribute('data-pending');

    await act(async () => {
      complete();
      await Promise.resolve();
    });
    await waitFor(() => expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument());
  });

  test('validates reset starting cash and surfaces reset errors in the dialog', async () => {
    const user = userEvent.setup();
    const resetPortfolio = vi.spyOn(api, 'resetPortfolio').mockRejectedValueOnce(new Error('Reset unavailable.'));
    renderSettings();

    await screen.findByRole('heading', {name: 'Account'});
    await user.click(screen.getByRole('button', {name: 'Reset portfolio'}));
    const cashField = await screen.findByLabelText('Starting cash');
    await user.clear(cashField);
    await user.type(cashField, '5.00');
    const resetDialog = await screen.findByRole('alertdialog');
    await user.click(within(resetDialog).getByRole('button', {name: 'Reset portfolio'}));

    expect(await screen.findByText('Starting cash must be between $1,000.00 and $10,000,000.00.')).toBeInTheDocument();
    expect(resetPortfolio).not.toHaveBeenCalled();

    await user.clear(cashField);
    await user.type(cashField, '10000.00');
    await user.click(within(screen.getByRole('alertdialog')).getByRole('button', {name: 'Reset portfolio'}));
    expect(await screen.findByRole('alert')).toHaveTextContent('Reset unavailable.');
    expect(resetPortfolio).toHaveBeenCalledWith(1_000_000);
  });

  test('requires and validates the delete-account password before account deletion', async () => {
    const user = userEvent.setup();
    const deleteAccount = vi.spyOn(api, 'deleteAccount').mockRejectedValueOnce(
      new ApiError('Current password is incorrect.', 403, 'incorrect_password', 'current_password'),
    );
    renderSettings();

    await screen.findByRole('heading', {name: 'Account'});
    await user.click(screen.getByRole('button', {name: 'Delete account'}));
    await user.click(await screen.findByRole('button', {name: 'Delete forever'}));

    expect(await screen.findByText('Enter your current password to delete the account.')).toBeInTheDocument();
    expect(deleteAccount).not.toHaveBeenCalled();

    await user.type(within(screen.getByRole('alertdialog')).getByLabelText('Current password'), 'wrong-password');
    await user.click(within(screen.getByRole('alertdialog')).getByRole('button', {name: 'Delete forever'}));
    expect(await screen.findByText('Current password is incorrect.')).toBeInTheDocument();
    expect(deleteAccount).toHaveBeenCalledWith('wrong-password');
  });

  test('maps stable incorrect-password errors onto the password change field', async () => {
    const user = userEvent.setup();
    vi.spyOn(api, 'changePassword').mockRejectedValueOnce(
      new ApiError('Current password is incorrect.', 403, 'incorrect_password', 'current_password'),
    );
    renderSettings();

    await screen.findByRole('heading', {name: 'Account'});
    const currentFields = screen.getAllByLabelText('Current password');
    await user.type(currentFields[1], 'wrong-password');
    await user.type(screen.getByLabelText('New password'), 'replacement-password');
    await user.click(screen.getByRole('button', {name: 'Change password'}));

    await waitFor(() => expect(screen.getAllByText('Current password is incorrect.').length).toBeGreaterThan(0));
  });
});
