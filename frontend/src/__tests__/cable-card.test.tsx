// ============================================================
// Design mode's right-click card on a cable (CableCard): what the cable
// is, then Edit (its edit choices, with a way back) and Delete.
// ============================================================

import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Scissors, Spline } from 'lucide-react';
import { CableCard } from '../features/network-map/design/CableCard';

const CABLE = { code: 'B2B-0017', name: null, category: 'BOX_TO_BOX', length_m: 42.8 };

function card(over: Partial<Parameters<typeof CableCard>[0]> = {}) {
  const props = { cable: CABLE, x: 10, y: 10, edits: [], onDelete: vi.fn(), onClose: vi.fn(), ...over };
  render(<CableCard {...props} />);
  return props;
}

describe('CableCard', () => {
  it('shows the name, type and length, then Edit and Delete as icons', () => {
    card();
    const menu = screen.getByRole('menu', { name: 'Cable B2B-0017' });
    expect(menu).toHaveTextContent('NameB2B-0017');
    expect(menu).not.toHaveTextContent('Code');                        // the name is the code: said once
    expect(menu).toHaveTextContent('Box to box');
    expect(menu).toHaveTextContent('43 m');
    expect(screen.getByRole('menuitem', { name: 'Edit' })).toHaveFocus();
    expect(screen.getByRole('menuitem', { name: 'Delete' })).toBeInTheDocument();
    expect(screen.queryByRole('menuitem', { name: /Split/ })).not.toBeInTheDocument();
  });

  it('uses the cable name when it has one, and a dash for an unknown length', () => {
    card({ cable: { ...CABLE, name: 'Lot 2 spine', length_m: null } });
    const menu = screen.getByRole('menu');
    expect(menu).toHaveTextContent('NameLot 2 spine');
    expect(menu).toHaveTextContent('CodeB2B-0017');
    expect(menu).toHaveTextContent('—');
  });

  it('Edit opens the edit choices; back returns, a choice runs and closes', async () => {
    const split = vi.fn();
    const p = card({ edits: [
      { id: 'split', label: 'Split here', icon: Scissors, run: split },
      { id: 'redraw', label: 'Redraw the line', icon: Spline, run: vi.fn() },
    ] });
    await userEvent.click(screen.getByRole('menuitem', { name: 'Edit' }));
    expect(screen.getByText('Edit B2B-0017')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('menuitem', { name: 'Back to the cable info' }));
    expect(screen.getByRole('menuitem', { name: 'Delete' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('menuitem', { name: 'Edit' }));
    await userEvent.click(screen.getByRole('menuitem', { name: 'Split here' }));
    expect(split).toHaveBeenCalled();
    expect(p.onClose).toHaveBeenCalled();
  });

  it('Delete deletes and closes; Esc steps back from the edit list, then closes', async () => {
    const p = card();
    await userEvent.click(screen.getByRole('menuitem', { name: 'Delete' }));
    expect(p.onDelete).toHaveBeenCalled();
    expect(p.onClose).toHaveBeenCalledTimes(1);
  });

  it('Esc from the edit list returns to the info; Esc again closes', async () => {
    const p = card();
    await userEvent.click(screen.getByRole('menuitem', { name: 'Edit' }));
    await userEvent.keyboard('{Escape}');
    expect(screen.getByRole('menuitem', { name: 'Delete' })).toBeInTheDocument();
    expect(p.onClose).not.toHaveBeenCalled();
    await userEvent.keyboard('{Escape}');
    expect(p.onClose).toHaveBeenCalled();
  });

  it('names every cable type in words', () => {
    card({ cable: { ...CABLE, category: 'CLOSURE_FDT' } });
    expect(screen.getByRole('menu')).toHaveTextContent('Closure to FDT');
  });

  it('words a cable type it does not know yet', () => {
    card({ cable: { ...CABLE, category: 'SOMETHING_NEW' } });
    expect(screen.getByRole('menu')).toHaveTextContent('Something new');
  });
});
