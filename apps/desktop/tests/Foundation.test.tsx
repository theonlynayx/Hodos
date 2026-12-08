import { fireEvent, render, screen, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { Action, ActionMenu, Metric, SplitPane } from '../src/Foundation';
import { Trend } from '../src/ScientificCharts';
import i18n from '../src/i18n';

beforeEach(async () => {
  await i18n.changeLanguage('en');
});

describe('design system', () => {
  it('preserves measured zero and represents unavailable results without a numeric value', () => {
    render(
      <>
        <div aria-label="Measured">
          <Metric label="Count" value={0} unit="vehicles" state="observed" />
        </div>
        <div aria-label="Missing">
          <Metric label="Count" value={null} unit="vehicles" state="unavailable" />
        </div>
      </>,
    );
    expect(within(screen.getByLabelText('Measured')).getByText('0')).toBeVisible();
    expect(within(screen.getByLabelText('Measured')).getByText('Observed')).toBeVisible();
    expect(within(screen.getByLabelText('Missing')).getByText('Unavailable')).toBeVisible();
    expect(within(screen.getByLabelText('Missing')).queryByText('0')).not.toBeInTheDocument();
  });

  it('breaks the line at missing data and keeps the observed zero as a point', () => {
    const { container } = render(
      <Trend
        title="Counts"
        timeUnit="s"
        unit="vehicles"
        points={[
          { x: 0, value: 0 },
          { x: 1, value: 5 },
          { x: 2, value: null },
          { x: 3, value: 3 },
          { x: 4, value: 4 },
        ]}
      />,
    );
    expect(container.querySelectorAll('polyline')).toHaveLength(2);
    expect(container.querySelectorAll('circle')).toHaveLength(4);
    expect(container.querySelector('[data-missing] title')).toHaveTextContent('Unavailable');
    expect(container.querySelector('circle title')).toHaveTextContent('0 s · 0 vehicles');
  });

  it('exposes boundaries for keyboard resizing', () => {
    render(<SplitPane label="Resize" first="Media" second="Inspector" />);
    const separator = screen.getByRole('separator', { name: 'Resize' });
    fireEvent.keyDown(separator, { key: 'ArrowRight' });
    expect(separator).toHaveAttribute('aria-valuenow', '65');
    fireEvent.keyDown(separator, { key: 'End' });
    fireEvent.keyDown(separator, { key: 'ArrowRight' });
    expect(separator).toHaveAttribute('aria-valuenow', '75');
    fireEvent.keyDown(separator, { key: 'Home' });
    expect(separator).toHaveAttribute('aria-valuenow', '35');
  });

  it('returns focus to a closed action disclosure and prevents loading actions', () => {
    const handler = vi.fn();
    const { container } = render(
      <>
        <Action loading onClick={handler}>
          Saving
        </Action>
        <ActionMenu label="Options" items={[{ label: 'Open', onSelect: handler }]} />
      </>,
    );
    const loading = screen.getByRole('button', { name: 'Saving' });
    expect(loading).toBeDisabled();
    expect(loading).toHaveAttribute('aria-busy', 'true');
    fireEvent.click(loading);
    const menu = container.querySelector('details')!;
    menu.open = true;
    fireEvent.keyDown(screen.getByRole('button', { name: 'Open' }), { key: 'Escape' });
    expect(menu.open).toBe(false);
    expect(menu.querySelector('summary')).toHaveFocus();
    expect(handler).not.toHaveBeenCalled();
  });
});
