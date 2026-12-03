import {render, screen, waitFor, within} from '@testing-library/react';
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

describe('settings route behavior', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(api, 'me').mockResolvedValue({user: makeUser(), csrf_token: 'csrf', password_reset_available: true});
    vi.spyOn(api, 'portfolio').mockResolvedValue(makePortfolio());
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
