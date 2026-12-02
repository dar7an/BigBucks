import {render, screen} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {useState} from 'react';
import {describe, expect, test} from 'vitest';
import {PasswordField} from '../Fields';

function ControlledPassword() {
  const [value, setValue] = useState('');
  return <PasswordField label="Password" name="password" value={value} onValueChange={setValue} required />;
}

describe('PasswordField accessibility', () => {
  test('keeps password in the visible-text accessible name of the visibility toggle', async () => {
    const user = userEvent.setup();
    render(<ControlledPassword />);

    const show = screen.getByRole('button', {name: /password/i});
    expect(show).toHaveAccessibleName('Show password');

    await user.click(show);
    expect(screen.getByRole('button', {name: /password/i})).toHaveAccessibleName('Hide password');
  });
});
