import { useState } from 'react';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { ShellSlotsContext } from '../layouts/ShellSlots';
import { EquipmentTools } from '../features/network-map/EquipmentTools';
import { ManualToolbar } from '../features/network-map/design/ManualToolbar';
import { useDesignMapStore } from '../features/network-map/design/designStore';

vi.mock('../features/network-map/queries', () => ({
  useLayerRegistry: () => ({ data: { groups: [
    { key: 'civil', layers: [{ key: 'POLE', label: 'Pole' }] },
    { key: 'core', layers: [{ key: 'OLT', label: 'OLT' }] },
  ] }, isLoading: false, isError: false }),
}));

it('starts live placement from equipment symbols and keeps visibility separate', async () => {
  const onLiveDraw = vi.fn();
  function Workspace() {
    const [manualTools, setManualTools] = useState<HTMLDivElement | null>(null);
    return <ShellSlotsContext.Provider value={{ manualTools, designToolbar: null, designTitle: null }}>
      <div ref={setManualTools} />
      <EquipmentTools zoom={14} onLiveDraw={onLiveDraw} />
    </ShellSlotsContext.Provider>;
  }
  render(<MemoryRouter initialEntries={['/network']}><Workspace /></MemoryRouter>);
  await userEvent.click(screen.getByRole('button', { name: 'Core and active equipment' }));
  await userEvent.click(screen.getByRole('checkbox', { name: 'Show OLT' }));
  expect(onLiveDraw).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole('button', { name: 'OLT' }));
  expect(onLiveDraw).toHaveBeenCalledWith({ mode: 'device', type: 'OLT' });
  await userEvent.click(screen.getByRole('button', { name: 'Core and active equipment' }));
  await userEvent.click(screen.getByRole('checkbox', { name: 'Show OLT' }));
});
vi.mock('../features/network-map/design/designQueries', () => ({
  useDesign: () => ({ data: { status: 'DRAFT' } }),
  useOperationLog: () => ({ data: {} }),
  useUndoRedo: () => ({ undo: { mutate: vi.fn() }, redo: { mutate: vi.fn() } }),
}));

it('toggles all tools through Manual design without a toolbar close button', async () => {
  useDesignMapStore.getState().open('toolbar-close-test');
  useDesignMapStore.getState().setManual(true);
  function Workspace() {
    const [manualTools, setManualTools] = useState<HTMLDivElement | null>(null);
    const { manual, setManual } = useDesignMapStore();
    return <ShellSlotsContext.Provider value={{ manualTools, designToolbar: null, designTitle: null }}>
      <div ref={setManualTools} />
      <button onClick={() => setManual(!manual)}>Manual design</button>
      <EquipmentTools zoom={14} />
      {manual && <ManualToolbar designId="toolbar-close-test" busy={false} />}
    </ShellSlotsContext.Provider>;
  }
  render(<MemoryRouter initialEntries={['/network?design=toolbar-close-test']}><Workspace /></MemoryRouter>);
  expect(screen.getByRole('button', { name: 'Splitters' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Select' })).toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Splitters' }));
  await userEvent.click(screen.getByRole('button', { name: '1x4 dual FDT' }));
  expect(useDesignMapStore.getState().edit).toMatchObject({ tool: 'add', subtype: 'FDT', preset: { attributes: { equipment_variant: '1x4 dual FDT' } } });
  expect(screen.getByRole('button', { name: 'Splitters' })).toHaveAttribute('aria-expanded', 'false');
  expect(screen.queryByRole('button', { name: '1x4 dual FDT' })).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Civil and support structures' }));
  expect(screen.getByRole('button', { name: 'Concrete pole' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Galvanized pole' })).toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Wooden pole' }));
  expect(useDesignMapStore.getState().edit).toMatchObject({ tool: 'add', subtype: 'POLE', preset: { attributes: { material: 'WOOD', equipment_variant: 'Wooden pole' } } });
  expect(screen.queryByRole('button', { name: 'Wooden pole' })).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Close the manual tools' })).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Manual design' }));
  expect(screen.queryByRole('button', { name: 'Splitters' })).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Cables' })).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Select' })).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Manual design' }));
  expect(screen.getByRole('button', { name: 'Splitters' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Cables' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Select' })).toBeInTheDocument();
});
