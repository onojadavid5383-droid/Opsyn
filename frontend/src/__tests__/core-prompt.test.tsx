// ============================================================
// Trunk cables ask for their cores before they are drawn (CorePrompt and
// the store's pickCable / answerCores); box-to-box and drops do not.
// ============================================================

import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { CorePrompt } from '../features/network-map/design/CorePrompt';
import { useDesignMapStore } from '../features/network-map/design/designStore';
import { INITIAL } from '../features/network-map/design/editMachine';

describe('cable cores', () => {
  beforeEach(() => useDesignMapStore.setState({ designId: 'd1', manual: false, edit: INITIAL, askCores: null, runner: null }));

  it('asks a trunk cable for its cores before drawing; a box-to-box cable starts at once', () => {
    const st = () => useDesignMapStore.getState();
    st().pickCable('CLOSURE_FDT', 12);
    expect(st().askCores).toBe('CLOSURE_FDT');
    expect(st().edit.tool).toBe('select');
    st().answerCores(48);
    expect(st()).toMatchObject({ askCores: null, edit: { tool: 'cable', subtype: 'CLOSURE_FDT', preset: { fiber_count: 48 } } });
    st().pickCable('BOX_TO_BOX', 12);
    expect(st()).toMatchObject({ askCores: null, edit: { tool: 'cable', subtype: 'BOX_TO_BOX', preset: { fiber_count: 12 } } });
    st().pickCable('FEEDER', 12);
    st().answerCores(null);                                                       // cancelled: nothing starts
    expect(st()).toMatchObject({ askCores: null, edit: { subtype: 'BOX_TO_BOX' } });
  });

  it('offers the core counts, 24 first for a closure to FDT, and says how they are shared out', async () => {
    const onChoose = vi.fn();
    render(<CorePrompt category="CLOSURE_FDT" onChoose={onChoose} onCancel={() => {}} />);
    expect(screen.getByRole('dialog', { name: 'Closure to FDT cable cores' })).toHaveTextContent(/next 2 cores \(4 for Dual-PON\)/);
    expect(screen.getByRole('radio', { name: '24' })).toHaveAttribute('aria-checked', 'true');
    await userEvent.click(screen.getByRole('radio', { name: '48' }));
    await userEvent.click(screen.getByRole('button', { name: /Draw with 48 cores/ }));
    expect(onChoose).toHaveBeenCalledWith(48);
  });

  it('Esc or Cancel closes it without drawing', async () => {
    const onCancel = vi.fn();
    render(<CorePrompt category="DISTRIBUTION" onChoose={() => {}} onCancel={onCancel} />);
    expect(screen.getByRole('radio', { name: '12' })).toHaveAttribute('aria-checked', 'true');
    await userEvent.keyboard('{Escape}');
    await userEvent.click(screen.getByRole('button', { name: /Cancel/ }));
    expect(onCancel).toHaveBeenCalledTimes(2);
  });
});
