import {render, screen} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {describe, expect, test} from 'vitest';
import {LineChart} from '../LineChart';

const points = [
  {date: '2026-01-01', values: [10000]},
  {date: '2026-01-02', values: [10100]},
  {date: '2026-01-03', values: [10250]},
];

describe('LineChart accessibility', () => {
  test('exposes exact keyboard-selected values through slider semantics and keeps table data in a clipped wrapper', async () => {
    const user = userEvent.setup();
    const {container} = render(<LineChart points={points} seriesNames={['Value']} ariaLabel="Portfolio value history" />);

    const chart = screen.getByRole('slider', {name: 'Portfolio value history'});
    expect(chart).toHaveAttribute('aria-valuemax', '3');
    expect(container.querySelector('.sr-only > table')).not.toBeNull();
    expect(container.querySelector('.sr-only > table')?.textContent).toContain('2026-01-01');

    await user.tab();
    expect(chart).toHaveFocus();
    expect(chart).toHaveAttribute('aria-valuetext', expect.stringContaining('Jan 3'));
    expect(screen.getByText('Value $102.50')).toBeInTheDocument();

    await user.keyboard('{ArrowLeft}');
    expect(chart).toHaveAttribute('aria-valuenow', '2');
    expect(chart).toHaveAttribute('aria-valuetext', expect.stringContaining('$101.00'));
    expect(screen.getByText('Value $101.00')).toBeInTheDocument();
  });

  test('does not draw a misleading synthetic range for one point', () => {
    render(<LineChart points={[points[0]]} seriesNames={['Value']} ariaLabel="Portfolio value history" />);

    expect(screen.getByRole('status')).toHaveTextContent('Insufficient data to draw a meaningful chart.');
    expect(screen.getByRole('status')).toHaveTextContent(/Only Jan 1.*available: Value \$100\.00/);
    expect(screen.queryByRole('slider')).not.toBeInTheDocument();
  });
});
