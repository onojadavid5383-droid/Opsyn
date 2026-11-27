import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { PickedAsset, PickedCable } from '../features/network-map/NetworkLayers';
import { DesignFeatureActions } from '../features/network-map/design/DesignFeatureActions';
import { useDesignMapStore } from '../features/network-map/design/designStore';

const cable: PickedCable = {
  kind: 'cable', source: 'design', id: 'cable-1', asset_code: 'B2B-01', cable_category: 'BOX_TO_BOX',
  lifecycle_status: 'DESIGNED', route_method: 'ROAD_GRAPH', length_m: 54, fiber_count: null, lngLat: [3.35, 6.6],
  endpoints: { start: { assetId: 'fat-2', code: 'FAT-02' }, end: { assetId: 'fat-3', code: 'FAT-03' } },
};
const asset: PickedAsset = {
  kind: 'asset', source: 'design', id: 'fat-1', asset_code: 'FAT-01', asset_type: 'FAT',
  name: '', lifecycle_status: 'DESIGNED', lngLat: [3.36, 6.61],
};

beforeEach(() => useDesignMapStore.getState().open('design-1'));
afterEach(() => useDesignMapStore.setState(useDesignMapStore.getInitialState()));

it('opens history from an icon button beside Edit and Delete', async () => {
  const onHistory = vi.fn();
  render(<DesignFeatureActions picked={cable} onClose={vi.fn()} onHistory={onHistory} />);
  const history = screen.getByRole('button', { name: 'History' });
  expect(history.previousElementSibling).toBe(screen.getByRole('button', { name: 'Delete' }));
  expect(history).toHaveTextContent(/^$/);
  await userEvent.click(history);
  expect(onHistory).toHaveBeenCalledOnce();
});

it('starts a cable split at the selected position from Edit', async () => {
  const user = userEvent.setup();
  const onClose = vi.fn();
  const run = vi.fn();
  useDesignMapStore.getState().setRunner(run);
  render(<DesignFeatureActions picked={cable} onClose={onClose} />);

  expect(screen.queryByRole('button', { name: 'Split with closure' })).not.toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Edit' }));
  expect(screen.queryByRole('button', { name: 'Extend cable' })).not.toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Split with closure' }));
  expect(run).toHaveBeenCalledWith({ op: 'SPLIT_CABLE', id: cable.id, lng: 3.35, lat: 6.6, insert_asset_type: 'CLOSURE' });
  expect(onClose).toHaveBeenCalledOnce();
});

it('starts Move with the selected device', async () => {
  const user = userEvent.setup();
  render(<DesignFeatureActions picked={asset} onClose={vi.fn()} />);
  await user.click(screen.getByRole('button', { name: 'Edit' }));
  await user.click(screen.getByRole('button', { name: 'Move device' }));
  expect(useDesignMapStore.getState().edit).toMatchObject({ tool: 'move', picks: [{ id: asset.id }] });
});

it('closes Edit with Escape and returns focus to its toggle', async () => {
  const user = userEvent.setup();
  render(<DesignFeatureActions picked={cable} onClose={vi.fn()} />);
  const edit = screen.getByRole('button', { name: 'Edit' });
  await user.click(edit);
  screen.getByRole('button', { name: 'Edit vertices' }).focus();
  await user.keyboard('{Escape}');
  expect(edit).toHaveFocus();
  expect(edit).toHaveAttribute('aria-expanded', 'false');
});

it('disconnects the selected end without deleting the cable', async () => {
  const user = userEvent.setup();
  const run = vi.fn();
  useDesignMapStore.getState().setRunner(run);
  render(<DesignFeatureActions picked={cable} onClose={vi.fn()} />);
  await user.click(screen.getByRole('button', { name: 'Edit' }));
  await user.click(screen.getByRole('button', { name: 'Cable ends' }));
  expect(screen.getByText('FAT-03')).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Disconnect cable end' }));
  expect(run).toHaveBeenCalledWith({ op: 'SET_CABLE_END', id: cable.id, end: 'end', expected_asset_id: 'fat-3', asset_id: null });
});

it('reconnects the chosen end after selecting a box on the map', async () => {
  const user = userEvent.setup();
  const run = vi.fn();
  useDesignMapStore.getState().setRunner(run);
  render(<DesignFeatureActions picked={cable} onClose={vi.fn()} />);
  await user.click(screen.getByRole('button', { name: 'Edit' }));
  await user.click(screen.getByRole('button', { name: 'Cable ends' }));
  await user.click(screen.getByRole('button', { name: 'Reconnect cable start' }));
  const send = useDesignMapStore.getState().send;
  send({ type: 'CLICK', target: { kind: 'asset', id: asset.id, code: asset.asset_code, assetType: 'FAT', lng: 3.36, lat: 6.61 } });
  expect(run).toHaveBeenCalledWith({ op: 'SET_CABLE_END', id: cable.id, end: 'start', expected_asset_id: 'fat-2', asset_id: asset.id });
  send({ type: 'DONE' });
  expect(useDesignMapStore.getState().edit.tool).toBe('select');
});

it.each([
  [asset, 'DELETE_ASSET'], [cable, 'DELETE_CABLE'],
] as const)('deletes the selected $kind through the existing undoable operation', async (picked, op) => {
  const run = vi.fn();
  const onClose = vi.fn();
  useDesignMapStore.getState().setRunner(run);
  render(<DesignFeatureActions picked={picked} onClose={onClose} />);
  await userEvent.click(screen.getByRole('button', { name: 'Delete' }));
  expect(run).toHaveBeenCalledWith({ op, id: picked.id });
  expect(onClose).toHaveBeenCalledOnce();
});
