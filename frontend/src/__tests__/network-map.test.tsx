// ============================================================
// Network GIS Phase 1 — /network map UI.
// jsdom has no WebGL, so MapLibre itself is never started here: the pure
// parts (symbology expressions, scale, store, tile URL) are tested
// directly, the panels against a mocked network API, and the tool rail
// against a stand-in map object. Real rendering is checked in a browser
// (Playwright + Edge screenshots).
// ============================================================

import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { ReactNode } from 'react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import type {
  GisLayerRegistry, NetAsset, NetAssetConnections, NetAssetSummary, NetCable, NetCatalogue, NetConnectionInventory, NetFieldSpec, NetFibre, NetTrace,
} from '@shared';

vi.mock('../api/network.api', async (orig) => {
  const actual = await orig<typeof import('../api/network.api')>();
  return {
    ...actual,
    networkApi: {
      layers: vi.fn(), bounds: vi.fn(), search: vi.fn(), list: vi.fn(),
      get: vi.fn(), update: vi.fn(), syncUploaded: vi.fn(),
      catalogue: vi.fn(), cables: vi.fn(), getCable: vi.fn(), updateCable: vi.fn(),
      createDevice: vi.fn(), createCablePlaceholder: vi.fn(),
      connections: vi.fn(), trace: vi.fn(), utilisation: vi.fn(), createConnection: vi.fn(), deleteConnection: vi.fn(),
      previewConnection: vi.fn(), confirmConnection: vi.fn(), ports: vi.fn().mockResolvedValue({ ports: [], cables: [] }),
      splices: vi.fn(), addSpliceTray: vi.fn(),
      fibres: vi.fn(), setFibre: vi.fn(),
      uploadTypes: vi.fn(), uploadTemplate: vi.fn(), changeSets: vi.fn().mockResolvedValue([]),
      timeline: vi.fn().mockResolvedValue({ kind: 'asset', id: 'x', code: 'x', type: 'FAT', status: 'ACTIVE', live: true, events: [] }),
    },
  };
});

// The inspector's History section (Network GIS Phase 8) reads the audit trail
vi.mock('../api/design.api', () => ({ designApi: { entityHistory: vi.fn().mockResolvedValue([]) } }));

import { networkApi, tileUrlTemplate, isApiUrl } from '../api/network.api';
import {
  ASSET_GLYPH, ASSET_TIER, ASSET_TYPES, CABLE_CATEGORIES, CABLE_STYLE, TIER_COLOR,
  assetIconExpr, cableCasingWidthExpr, cableWidth, iconName, iconVariant,
} from '../features/network-map/symbology';
import { formatLength, scaleFor } from '../features/network-map/mapMath';
import { useNetworkMapStore } from '../features/network-map/store';
import { markerSvg } from '../features/network-map/markerImages';
import { LayerPanel } from '../features/network-map/LayerPanel';
import { MapSearch } from '../features/network-map/MapSearch';
import { AssetInspector } from '../features/network-map/AssetInspector';
import { ToolRail } from '../features/network-map/ToolRail';
import { MapInstanceProvider, type MapCtx } from '../features/network-map/mapContext';
import { AttributeView } from '../features/network-map/AttributeFields';
import { formatField, humaniseOption, mergeDraft, toDraft } from '../features/network-map/attributeFormat';
import { NetworkRegister } from '../features/network-map/NetworkRegister';
import { TracePanel } from '../features/network-map/TracePanel';
import { FibresSection } from '../features/network-map/TopologySections';
import { MapContextMenu } from '../features/network-map/MapContextMenu';
import { LiveMapDraw } from '../features/network-map/LiveMapDraw';

const api = vi.mocked(networkApi);

describe('live map drawing', () => {
  function drawing(mode: 'device' | 'cable') {
    let click: (event: { lngLat: { wrap: () => { lng: number; lat: number } } }) => void;
    const canvas = document.createElement('canvas');
    const map = {
      getCanvas: () => canvas, getContainer: () => canvas, getStyle: () => ({}), getSource: () => ({ setData: vi.fn() }),
      addSource: vi.fn(), addLayer: vi.fn(), removeSource: vi.fn(), removeLayer: vi.fn(),
      on: (_event: string, listener: typeof click) => { click = listener; }, off: vi.fn(),
      easeTo: vi.fn(), getZoom: () => 10,
    } as unknown as MapCtx['map'];
    const onSaved = vi.fn();
    wrap(<LiveMapDraw map={map} catalogue={CATALOGUE}
      selection={mode === 'device' ? { mode, type: 'SPLITTER' } : { mode, type: 'DROP' }}
      onClose={vi.fn()} onSaved={onSaved} />);
    return { onSaved, point: (lng: number, lat: number) => act(() => click({ lngLat: { wrap: () => ({ lng, lat }) } })) };
  }

  it('requires a location and saves the selected point as an installed device', async () => {
    api.createDevice.mockResolvedValue(ASSET);
    const { point, onSaved } = drawing('device');
    expect(screen.queryByRole('button', { name: 'Save' })).not.toBeInTheDocument();
    point(3.35, 6.6);
    expect(screen.getByRole('heading', { name: 'Splitter attributes' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Move point' }));
    point(3.36, 6.61);
    await userEvent.selectOptions(screen.getByLabelText('Split ratio'), '1:8');
    await userEvent.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(onSaved).toHaveBeenCalledWith(ASSET.id, 'asset'));
    expect(api.createDevice).toHaveBeenCalledWith(expect.objectContaining({
      lifecycle_status: 'ACTIVE', geometry: { type: 'Point', coordinates: [3.36, 6.61] },
      attributes: { split_ratio: '1:8' },
    }));
  });

  it('can undo a vertex before saving a cable placeholder', async () => {
    api.createCablePlaceholder.mockResolvedValue(CABLE);
    const { point, onSaved } = drawing('cable');
    point(3.35, 6.6);
    expect(screen.getByRole('button', { name: 'Finish route' })).toBeDisabled();
    point(3.36, 6.61);
    await userEvent.click(screen.getByRole('button', { name: 'Undo point' }));
    point(3.37, 6.62);
    await userEvent.click(screen.getByRole('button', { name: 'Finish route' }));
    await userEvent.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(onSaved).toHaveBeenCalledWith(CABLE.id, 'cable'));
    expect(api.createCablePlaceholder).toHaveBeenCalledWith(expect.objectContaining({
      coordinates: [[3.35, 6.6], [3.37, 6.62]],
    }));
  });
});

function wrap(ui: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

const REGISTRY: GisLayerRegistry = {
  revision: 'abc123',
  tiles: {
    group: 'network', url_template: '/gis/tiles/network/{z}/{x}/{y}.mvt',
    min_zoom: 0, max_zoom: 20, source_layers: { assets: 'assets', cables: 'cables' },
  },
  contained_min_zoom: 18,
  live_states: ['ACTIVE', 'FAULTY', 'VERIFIED'],
  lifecycle_states: ['ACTIVE'],
  groups: [
    { key: 'core', label: 'Core and active equipment', kind: 'asset', layers: [
      { key: 'OLT', label: 'OLT', kind: 'asset', tier: 'core', min_zoom: 0, count: 2, source_layer: 'assets' },
      { key: 'POP', label: 'POP', kind: 'asset', tier: 'core', min_zoom: 0, count: 0, source_layer: 'assets' },
    ] },
    { key: 'distribution', label: 'Distribution', kind: 'asset', layers: [
      { key: 'SPLITTER', label: 'Splitter', kind: 'asset', tier: 'distribution', min_zoom: 12, count: 4, source_layer: 'assets' },
    ] },
    { key: 'cables', label: 'Cables', kind: 'cable', layers: [
      { key: 'FEEDER', label: 'Feeder', kind: 'cable', tier: 'cables', min_zoom: 0, count: 1, source_layer: 'cables' },
    ] },
  ],
};

beforeEach(() => {
  localStorage.clear();
  useNetworkMapStore.setState({ hidden: [], basemap: 'light', panelOpen: true, selectedId: null, inspectorOpen: false });
  vi.clearAllMocks();
});

// ── Symbology ────────────────────────────────────────────────

describe('symbology', () => {
  it('gives every asset type a tier, a glyph and three marker images', () => {
    for (const t of ASSET_TYPES) {
      expect(ASSET_TIER[t]).toBeDefined();
      expect(ASSET_GLYPH[t]).toBeDefined();
      for (const v of ['ok', 'fault', 'verify'] as const) {
        const svg = markerSvg(t, v);
        expect(svg).toContain(TIER_COLOR[ASSET_TIER[t]]);
        expect(svg).toMatch(/^<svg /);
      }
    }
    expect(iconName('FAT', 'fault')).toBe('net-FAT-fault');
  });

  it('marks faults with a badge as well as colour', () => {
    const ok = markerSvg('OLT', 'ok');
    const fault = markerSvg('OLT', 'fault');
    expect(fault.length).toBeGreaterThan(ok.length);
    expect(fault).toContain('<rect');                    // the "!" of the badge
    expect(markerSvg('OLT', 'verify')).toContain('stroke-dasharray');
  });

  it('maps lifecycle to marker variants', () => {
    expect(iconVariant('FAULTY')).toBe('fault');
    expect(iconVariant('VERIFIED')).toBe('verify');
    expect(iconVariant('ACTIVE')).toBe('ok');
    // the style expression uses the same naming as iconName()
    expect(JSON.stringify(assetIconExpr)).toContain('"net-"');
  });

  it('keeps zoom interpolation at the top level of every cable width', () => {
    for (const expr of [cableWidth(), cableWidth(0.6), cableWidth(1, 8), cableCasingWidthExpr]) {
      expect((expr as unknown[])[0]).toBe('interpolate');
      expect((expr as unknown[])[2]).toEqual(['zoom']);
      expect(JSON.stringify((expr as unknown[]).slice(3))).not.toContain('"zoom"');
    }
  });

  it('styles every cable category', () => {
    for (const c of CABLE_CATEGORIES) expect(CABLE_STYLE[c].width).toBeGreaterThan(0);
  });
});

// ── Pure helpers ─────────────────────────────────────────────

describe('map maths', () => {
  it('picks a round scale that fits', () => {
    const z16 = scaleFor(6.6, 16);
    expect(z16.label).toMatch(/^(1|2|5)0* m$/);
    expect(z16.px).toBeLessThanOrEqual(110);
    expect(scaleFor(6.6, 8).label).toMatch(/km$/);
  });

  it('formats cable lengths', () => {
    expect(formatLength(342.4)).toBe('342 m');
    expect(formatLength(1520)).toBe('1.52 km');
    expect(formatLength(null)).toBe('Unknown');
  });

  it('builds a tile URL with literal placeholders and the revision', () => {
    const url = tileUrlTemplate(REGISTRY);
    expect(url).toMatch(/\/gis\/tiles\/network\/\{z\}\/\{x\}\/\{y\}\.mvt\?rev=abc123$/);
    expect(isApiUrl(url)).toBe(true);
    expect(isApiUrl('https://tile.openstreetmap.org/1/0/0.png')).toBe(false);
  });
});

// ── Store ────────────────────────────────────────────────────

describe('network map store', () => {
  it('toggles and remembers layers', () => {
    useNetworkMapStore.getState().toggleLayer('OLT');
    expect(useNetworkMapStore.getState().hidden).toEqual(['OLT']);
    expect(JSON.parse(localStorage.getItem('opsyn-network-map')!).hidden).toEqual(['OLT']);
    useNetworkMapStore.getState().setLayers(['OLT', 'POP'], false);
    expect(useNetworkMapStore.getState().hidden.sort()).toEqual(['OLT', 'POP']);
    useNetworkMapStore.getState().setLayers(['OLT', 'POP'], true);
    expect(useNetworkMapStore.getState().hidden).toEqual([]);
  });

  it('keeps an open inspector on the new selection and closes it on clear', () => {
    const st = useNetworkMapStore.getState();
    st.openInspector('a');
    st.select('b');
    expect(useNetworkMapStore.getState()).toMatchObject({ selectedId: 'b', inspectorOpen: true });
    useNetworkMapStore.getState().select(null);
    expect(useNetworkMapStore.getState()).toMatchObject({ selectedId: null, inspectorOpen: false });
  });
});

// ── Layer panel ──────────────────────────────────────────────

describe('LayerPanel', () => {
  it('lists layers with live counts and a zoom hint', () => {
    wrap(<LayerPanel registry={REGISTRY} loading={false} error={false} zoom={10} onHide={vi.fn()} />);
    expect(screen.getByRole('heading', { level: 1, name: 'Network map' })).toBeInTheDocument();
    expect(screen.getByText('6 assets and 1 cables in service')).toBeInTheDocument();
    const dist = screen.getByRole('region', { name: 'Distribution' });
    expect(within(dist).getByText('Zoom in to 12 to see')).toBeInTheDocument();
    expect(within(dist).getByLabelText('4 in service')).toBeInTheDocument();
  });

  it('folds types with nothing in service behind a toggle', async () => {
    const user = userEvent.setup();
    wrap(<LayerPanel registry={REGISTRY} loading={false} error={false} zoom={14} onHide={vi.fn()} />);
    const core = screen.getByRole('region', { name: 'Core and active equipment' });
    expect(within(core).queryByText('POP')).not.toBeInTheDocument();
    await user.click(within(core).getByRole('button', { name: 'Show 1 type' }));
    expect(within(core).getByText('POP')).toBeInTheDocument();
    expect(within(core).getByRole('button', { name: 'Hide types with nothing in service' })).toHaveAttribute('aria-expanded', 'true');
  });

  it('switches a layer and a whole group off', async () => {
    const user = userEvent.setup();
    wrap(<LayerPanel registry={REGISTRY} loading={false} error={false} zoom={14} onHide={vi.fn()} />);
    await user.click(screen.getByRole('checkbox', { name: /Splitter/ }));
    expect(useNetworkMapStore.getState().hidden).toEqual(['SPLITTER']);
    await user.click(screen.getByRole('checkbox', { name: 'Core and active equipment' }));
    expect(useNetworkMapStore.getState().hidden.sort()).toEqual(['OLT', 'POP', 'SPLITTER']);
  });

  it('syncs uploaded assets and reports the result', async () => {
    api.syncUploaded.mockResolvedValue({ mirrored: { olts: 2, cabinets: 3, splitter_boxes: 4 }, skipped: [] });
    const user = userEvent.setup();
    wrap(<LayerPanel registry={REGISTRY} loading={false} error={false} zoom={14} onHide={vi.fn()} />);
    await user.click(screen.getByRole('button', { name: 'Sync uploads' }));
    expect(await screen.findByText('Synced 9 uploaded assets.')).toBeInTheDocument();
  });
});

// ── Search ───────────────────────────────────────────────────

const OLT: NetAssetSummary = {
  id: '11111111-1111-1111-1111-111111111111', asset_code: 'OLT-IKJ-01', asset_type: 'OLT',
  name: 'Allen POP', lifecycle_status: 'ACTIVE', lng: 3.353, lat: 6.601,
};

describe('MapSearch', () => {
  it.each(['design', 'project', 'run preview'])('searches only the open %s', async label => {
    api.search.mockClear();
    const choose = vi.fn();
    const liveChoose = vi.fn();
    const user = userEvent.setup();
    wrap(<MapSearch typeLabel={t => t} onChoose={liveChoose} onCoordinates={vi.fn()}
      scope={{ label, pending: false, error: false, items: [
        { id: 'fdt1', code: 'FDT-OML-20', name: 'Distribution point', label: 'FDT', choose },
      ] }} />);
    await user.click(screen.getByRole('button', { name: 'Open asset search' }));
    const input = screen.getByRole('combobox', { name: `Find an item in this ${label}` });
    await user.type(input, 'FDT-0022');
    expect(await screen.findByText(/No item in this/)).toBeInTheDocument();
    await user.clear(input);
    await user.type(input, 'FDT');
    await screen.findByRole('option', { name: /FDT-OML-20/ });
    await user.keyboard('{Enter}');
    expect(choose).toHaveBeenCalledOnce();
    expect(api.search).not.toHaveBeenCalled();
    expect(liveChoose).not.toHaveBeenCalled();
  });

  it('searches by the chosen field and flies to the chosen result', async () => {
    api.search.mockResolvedValue([OLT]);
    const onChoose = vi.fn();
    const user = userEvent.setup();
    wrap(<MapSearch typeLabel={t => t} onChoose={onChoose} onCoordinates={vi.fn()} />);
    expect(screen.queryByRole('combobox', { name: 'Find an asset' })).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Open asset search' }));
    expect(screen.getByRole('combobox', { name: 'Find an asset' })).toHaveFocus();
    await user.selectOptions(screen.getByLabelText('Search by'), 'code');
    await user.type(screen.getByRole('combobox', { name: 'Find an asset' }), 'OLT-IKJ');
    const option = await screen.findByRole('option', { name: /OLT-IKJ-01/ });
    expect(api.search).toHaveBeenLastCalledWith('OLT-IKJ', 'code', undefined);
    expect(option).toHaveAttribute('aria-selected', 'true');
    await user.keyboard('{Enter}');
    expect(onChoose).toHaveBeenCalledWith(OLT);
    expect(screen.getByRole('button', { name: 'Open asset search' })).toHaveFocus();
  });

  it('explains an empty result', async () => {
    api.search.mockResolvedValue([]);
    const user = userEvent.setup();
    wrap(<MapSearch typeLabel={t => t} onChoose={vi.fn()} onCoordinates={vi.fn()} />);
    await user.click(screen.getByRole('button', { name: 'Open asset search' }));
    await user.type(screen.getByRole('combobox', { name: 'Find an asset' }), 'ZZZ');
    expect(await screen.findByText(/No asset in service matches "ZZZ"/)).toBeInTheDocument();
    await user.keyboard('{Escape}');
    expect(screen.getByRole('button', { name: 'Open asset search' })).toHaveFocus();
  });

  it('validates coordinates and submits latitude followed by longitude', async () => {
    const user = userEvent.setup();
    const onCoordinates = vi.fn();
    wrap(<MapSearch typeLabel={t => t} onChoose={vi.fn()} onCoordinates={onCoordinates} />);
    await user.click(screen.getByRole('button', { name: 'Open asset search' }));
    await user.selectOptions(screen.getByLabelText('Search by'), 'coordinates');
    const input = screen.getByRole('searchbox', { name: 'Latitude, longitude' });
    await user.type(input, '91, 3.3792');
    await user.click(screen.getByRole('button', { name: 'Go' }));
    expect(screen.getByRole('alert')).toBeInTheDocument();
    expect(onCoordinates).not.toHaveBeenCalled();
    await user.clear(input);
    await user.type(input, '6.5244, -3.3792{Enter}');
    expect(onCoordinates).toHaveBeenCalledWith(6.5244, -3.3792);
    expect(screen.getByRole('button', { name: 'Open asset search' })).toHaveFocus();
  });
});

// ── Inspector ────────────────────────────────────────────────

const ASSET: NetAsset = {
  id: OLT.id, asset_code: 'SPL-ALN-02', asset_type: 'SPLITTER', name: 'SPL-ALN-02', description: null,
  lifecycle_status: 'ACTIVE', creation_method: 'IMPORTED',
  geometry: { type: 'Point', coordinates: [3.3572, 6.6051] }, lng: 3.3572, lat: 6.6051,
  attributes: {
    split_ratio: '1:16', splitter_level: 'Second-Level',
    legacy_cabinet_asset_id: 'cab-id', legacy_cabinet_code: 'CAB-ALN-01',
  },
  capacity: 16, used_capacity: null, parent: null, children_count: 0,
  project_id: null, design_id: null, lineage_id: 'l', source_table: 'splitter_boxes',
  allowed_transitions: ['FAULTY', 'RETIRED'],
  created_at: '2026-09-25T10:00:00Z', updated_at: '2026-09-25T10:00:00Z',
};

const spec = (key: string, label: string, kind: NetFieldSpec['kind'], extra: Partial<NetFieldSpec> = {}): NetFieldSpec =>
  ({ key, label, kind, unit: null, options: [], min: null, help: null, ...extra });

const CATALOGUE = {
  tiers: [], lifecycle_states: ['ACTIVE', 'FAULTY', 'RETIRED'], live_states: ['ACTIVE'],
  transitions: {}, creation_methods: [], route_methods: [], installation_types: [],
  connection_cascade: ['OLT', 'ODF', 'CABINET', 'FDT', 'FAT', 'ONU'],
  asset_types: [
    { code: 'SPLITTER', label: 'Splitter', tier: 'distribution', min_zoom: 12, code_prefix: 'SPL', code_example: 'SPL-0001',
      capacity_label: 'Output ports', attributes: [
        spec('split_ratio', 'Split ratio', 'enum', { options: ['1:8', '1:16'] }),
        spec('splitter_level', 'Level', 'enum', { options: ['First-Level', 'Second-Level'] }),
        spec('number_customer', 'Customers served', 'int', { min: 0 }),
      ] },
    { code: 'POLE', label: 'Pole', tier: 'civil', min_zoom: 13, code_prefix: 'POLE', code_example: 'POLE-0001',
      capacity_label: null, attributes: [
        spec('height_m', 'Height', 'number', { unit: 'm', min: 0 }),
        spec('material', 'Material', 'enum', { options: ['CONCRETE', 'CAST_IRON'] }),
        spec('existing', 'Existing structure', 'bool'),
      ] },
  ],
  cable_categories: [
    { code: 'DROP', label: 'Drop', min_zoom: 15, code_prefix: 'DRP', code_example: 'DRP-0001',
      attributes: [spec('cable_type', 'Cable type', 'enum', { options: ['FLAT_DROP', 'ADSS'] })] },
  ],
} as unknown as NetCatalogue;

const inspectorProps = {
  typeLabel: () => 'Splitter', cableLabel: () => 'Drop',
  onClose: vi.fn(), onZoomTo: vi.fn(), onFitBounds: vi.fn(), onGoTo: vi.fn(),
};

const CONNECTIONS: NetAssetConnections = {
  upstream: [{
    id: 'k1', connection_type: 'SPLIT', lifecycle_status: 'ACTIVE', derived_from: 'attr:parent_splitter',
    peer: { id: 'spl1', asset_code: 'SPL-ALN-01', asset_type: 'SPLITTER', name: null }, via_cable: null,
  }],
  downstream: [{
    id: 'k2', connection_type: 'DROP', lifecycle_status: 'ACTIVE', derived_from: null,
    peer: { id: 'onu1', asset_code: 'ONU-0001', asset_type: 'ONU', name: null },
    via_cable: { id: 'd1', asset_code: 'DRP-0001', cable_category: 'DROP', length_m: 42 },
  }],
};

describe('AssetInspector', () => {
  beforeEach(() => {
    api.catalogue.mockResolvedValue({ ...CATALOGUE, connection_types: ['FEED', 'SPLIT', 'DROP'] });
    api.connections.mockResolvedValue(CONNECTIONS);
    api.ports.mockResolvedValue({ ports: [], cables: [] });
    api.splices.mockResolvedValue({ cables: [], splices: [], trays: [] });
    api.utilisation.mockResolvedValue({ capacity: 16, used: 1, available: 15, pct: 6.3, state: 'ok', basis: 'connections', capacity_label: 'Output ports' });
  });

  it('shows installed cabinet ports and physical splice trays in Connection overview', async () => {
    api.get.mockResolvedValue({ ...ASSET, asset_type: 'CABINET', asset_code: 'CAB-0002' });
    const position = { id: 'port-1', label: 'T01/P01', no: 1 };
    api.ports.mockResolvedValue({
      ports: [{ ...position, type: 'CABINET', direction: 'BIDI', status: 'FREE', fibre: null }],
      cables: [],
      cabinet: { design_capacity: 12, module_size: 12, layout_recorded: true,
        modules: [{ label: 'T01', positions: [position, { id: 'port-2', label: 'T01/P02', no: 2 }] }] },
    });
    api.splices.mockResolvedValue({ cables: [], splices: [], trays: [{ id: 'tray-1', no: 1, capacity: 12, occupied: 2 }] });
    const user = userEvent.setup();
    wrap(<AssetInspector kind="asset" id={ASSET.id} {...inspectorProps} />);
    const overview = within(await screen.findByRole('tabpanel', { name: 'Overview' }));
    const port = await overview.findByRole('rowgroup', { name: 'Port T01/P01' });
    expect(within(port).getByRole('button', { name: 'Trace' })).toBeInTheDocument();
    expect(within(port).getByRole('button', { name: 'Record patch cord' })).toBeInTheDocument();
    expect(overview.queryByRole('rowgroup', { name: 'Port T01/P02' })).not.toBeInTheDocument();
    expect(await overview.findByText(/Tray 1 .* 2 of 12 positions occupied/)).toBeVisible();
    await user.click(overview.getByRole('button', { name: 'Record tray' }));
    expect(overview.getByRole('form', { name: 'Record splice tray' })).toBeVisible();
    await user.click(screen.getByRole('tab', { name: 'Virtual cabinet' }));
    expect(await screen.findByRole('button', { name: 'P02 Uninstalled' })).toBeDisabled();
  });

  it.each(['FAT', 'FDT'] as const)('shows the %s port mapping and fibre layout', async assetType => {
    api.get.mockResolvedValue({ ...ASSET, asset_type: assetType, asset_code: `${assetType}-0023` });
    api.ports.mockResolvedValue({
      ports: [{ id: 'output-1', label: 'OUT 1', no: 1, type: `${assetType}_OUT`,
        direction: 'OUT', status: 'FREE', fibre: null }],
      cables: [],
    });
    const user = userEvent.setup();
    wrap(<AssetInspector kind="asset" id={ASSET.id} {...inspectorProps} />);
    const port = await screen.findByRole('rowgroup', { name: 'Port OUT 1' });
    expect(within(port).getByRole('button', { name: 'Trace' })).toBeInTheDocument();
    expect(within(port).getByRole('button', { name: 'Connect' })).toBeInTheDocument();
    expect(within(port).getByRole('button', { name: 'Reservation of OUT 1' })).toBeInTheDocument();
    await user.click(screen.getByRole('tab', { name: 'Fibre layout' }));
    expect(await screen.findByRole('img', { name: '0 of 1 output ports in use' })).toBeInTheDocument();
  });

  it('shows the authoritative record, typed details, capacity and connections', async () => {
    api.get.mockResolvedValue(ASSET);
    const onGoTo = vi.fn();
    const user = userEvent.setup();
    wrap(<AssetInspector kind="asset" id={ASSET.id} {...inspectorProps} onGoTo={onGoTo} />);
    expect(await screen.findByRole('heading', { name: 'SPL-ALN-02' })).toBeInTheDocument();
    expect(screen.getByText('In service')).toBeInTheDocument();
    await user.click(screen.getByRole('tab', { name: 'Details' }));
    expect(await screen.findByText('Split ratio')).toBeInTheDocument();       // label from the catalogue
    expect(screen.getByText('1:16')).toBeInTheDocument();
    await user.click(await screen.findByRole('tab', { name: 'Capacity measures' }));
    expect(await screen.findByText('Output ports')).toBeInTheDocument();      // capacity meaning for the type
    expect(screen.getByText('Counted from the assets it feeds.')).toBeInTheDocument();   // where the number comes from
    expect(screen.getByText('Room to grow')).toBeInTheDocument();
    await user.click(screen.getByRole('tab', { name: 'Fibre layout' }));
    expect(screen.getByRole('img', { name: /0 of 16 output ports/ })).toBeInTheDocument();  // splitter section
    expect(screen.queryByText(/legacy/i)).not.toBeInTheDocument();

    // Connections from the topology API: derived ones explain themselves and cannot be removed here
    const connectionTab = screen.getByRole('tab', { name: 'Connection' });
    await user.click(connectionTab);
    expect(connectionTab).toHaveAttribute('aria-selected', 'true');
    const panel = within(screen.getByRole('tabpanel', { name: 'Connection' }));
    expect(panel.queryByRole('table', { name: /connections/ })).not.toBeInTheDocument();
    expect(panel.queryByRole('button', { name: 'Search connections' })).not.toBeInTheDocument();
    const overview = panel.getByRole('tab', { name: 'Overview' });
    overview.focus();
    await user.keyboard('{ArrowRight}');
    expect(connectionTab).toHaveAttribute('aria-selected', 'true');
    const upstream = within(panel.getByRole('tabpanel', { name: 'Upstream' }));
    expect(await upstream.findByText('From the upload: parent splitter')).toBeVisible();
    expect(upstream.queryByRole('button', { name: 'Remove the link with SPL-ALN-01' })).not.toBeInTheDocument();
    expect(upstream.queryByRole('button', { name: 'ONU-0001' })).not.toBeInTheDocument();
    await user.click(panel.getByRole('button', { name: 'Search connections' }));
    const search = panel.getByRole('searchbox', { name: 'Search connections' });
    expect(search).toHaveFocus();
    await user.type(search, 'ONU');
    expect(upstream.queryByRole('button', { name: 'SPL-ALN-01' })).not.toBeInTheDocument();
    await user.keyboard('{Escape}');
    expect(panel.queryByRole('searchbox')).not.toBeInTheDocument();
    await user.click(upstream.getByRole('button', { name: 'SPL-ALN-01' }));
    expect(onGoTo).toHaveBeenCalledWith({ id: 'spl1', code: 'SPL-ALN-01' });
    await user.click(panel.getByRole('tab', { name: 'Downstream' }));
    const downstream = within(panel.getByRole('tabpanel', { name: 'Downstream' }));
    expect(await downstream.findByText('Drop via DRP-0001, 42 m')).toBeVisible();
    expect(downstream.getByRole('button', { name: 'Remove the link with ONU-0001' })).toBeInTheDocument();
    expect(downstream.queryByRole('button', { name: 'SPL-ALN-01' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Trace to OLT' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Trace what it feeds' })).not.toBeInTheDocument();
  });

  it('requires a cable for equipment and saves the cableless ONU exception in the chosen direction', async () => {
    let recordedTray = false;
    api.addSpliceTray.mockImplementation(async () => {
      recordedTray = true;
      return { cables: [], splices: [], trays: [{ id: 'tray1', no: 1, capacity: 12, occupied: 0 }] };
    });
    api.get.mockResolvedValue(ASSET);
    api.search.mockResolvedValue([
      { ...OLT, id: 'cab9', asset_code: 'CAB-ALN-09', asset_type: 'CABINET' },
      { ...OLT, id: 'onu9', asset_code: 'ONU-09', asset_type: 'ONU' },
    ]);
    api.previewConnection.mockImplementation(async request => ({
      source: { asset_code: ASSET.asset_code, asset_type: ASSET.asset_type, ports: [], trays: [], continuations: [] },
      destination: { asset_code: request.dest_asset_id, asset_type: request.dest_asset_id === 'onu9' ? 'ONU' : 'CABINET',
        ports: [], trays: recordedTray && request.dest_asset_id === 'cab9'
          ? [{ id: 'tray1', no: 1, capacity: 12, positions: [1] }] : [], continuations: [] },
      cable_required: request.dest_asset_id !== 'onu9', default_category: null, cable_problem: null,
      cable_link_type: null, cable_endpoints: null, cores: [], usage: null, proposals: [],
    }));
    api.confirmConnection.mockImplementation(async body => ({ ...body, connection_id: 'link9' }));
    const user = userEvent.setup();
    wrap(<AssetInspector kind="asset" id={ASSET.id} {...inspectorProps} />);
    await user.click(await screen.findByRole('button', { name: 'Add connection' }));
    const form = screen.getByRole('form', { name: 'Add a connection' });
    expect(within(form).getByRole('combobox', { name: 'Buffer' })).toBeDisabled();
    expect(within(form).getByRole('option', { name: 'Select a cable first' })).toBeInTheDocument();
    await user.click(within(form).getByLabelText('SPL-ALN-02 feeds'));
    await user.type(within(form).getByLabelText('To device'), 'CAB-ALN');
    await user.click(await within(form).findByRole('button', { name: /CAB-ALN-09/ }));
    expect(within(form).getByRole('button', { name: 'Add connection' })).toBeDisabled();
    const trays = within(await within(form).findByRole('group', { name: 'cab9 splice trays' }));
    expect(trays.getByText(/No physical trays recorded/)).toBeVisible();
    await user.click(trays.getByRole('button', { name: 'Record tray' }));
    await user.type(trays.getByLabelText('Tray number'), '1');
    await user.type(trays.getByLabelText('Splice positions'), '12');
    await user.click(trays.getByRole('button', { name: 'Save tray' }));
    expect(await trays.findByText('1 recorded · 1 free positions')).toBeVisible();
    expect(api.addSpliceTray.mock.calls.at(-1)).toEqual(['cab9', { tray_no: 1, capacity: 12 }]);
    await user.click(within(form).getByRole('button', { name: 'Change to device' }));
    await user.type(within(form).getByLabelText('To device'), 'ONU');
    await user.click(await within(form).findByRole('button', { name: /ONU-09/ }));
    await user.selectOptions(within(form).getByLabelText('Link'), 'SPLIT');
    await waitFor(() => expect(within(form).getByRole('button', { name: 'Add connection' })).toBeEnabled());
    await user.click(within(form).getByRole('button', { name: 'Add connection' }));
    await waitFor(() => expect(api.confirmConnection.mock.calls.at(-1)?.[0]).toMatchObject({
      source_asset_id: ASSET.id, dest_asset_id: 'onu9', connection_type: 'SPLIT', assignments: [], confirmed: true,
    }));
  });

  it('groups cabinet capacity and timeline under the four primary tabs', async () => {
    api.get.mockResolvedValue({ ...ASSET, asset_type: 'CABINET' });
    const user = userEvent.setup();
    wrap(<AssetInspector kind="asset" id={ASSET.id} {...inspectorProps} />);
    const primary = within(await screen.findByRole('tablist', { name: 'Record sections' }));
    expect(primary.getAllByRole('tab').map(tab => tab.textContent?.trim())).toEqual([
      'Connection', 'Virtual cabinet', 'Maintenance', 'Details',
    ]);
    await user.click(primary.getByRole('tab', { name: 'Virtual cabinet' }));
    const cabinet = within(screen.getByRole('tabpanel', { name: 'Virtual cabinet' }));
    await user.click(cabinet.getByRole('tab', { name: 'Capacity measures' }));
    expect(cabinet.getByRole('tabpanel', { name: 'Capacity measures' })).toBeVisible();
    await user.click(primary.getByRole('tab', { name: 'Details' }));
    const details = within(screen.getByRole('tabpanel', { name: 'Details' }));
    await user.click(details.getByRole('tab', { name: 'Timeline' }));
    expect(details.getByRole('tabpanel', { name: 'Timeline' })).toBeVisible();
  });

  it('maps a batch of picked tray positions and ports to the selected cores', async () => {
    const cabinet = { ...ASSET, asset_code: 'CAB-BATCH', asset_type: 'CABINET' as const };
    api.get.mockResolvedValue(cabinet);
    api.search.mockResolvedValue([
      { ...OLT, id: 'fdt-far', asset_code: 'FDT-FAR', asset_type: 'FDT' },
      { ...OLT, id: 'odf-far', asset_code: 'ODF-FAR', asset_type: 'ODF' },
    ]);
    api.cables.mockResolvedValue({ items: [{ ...CABLE, asset_code: 'CBL-BATCH' }], page: 1, size: 8, total: 1, total_pages: 1 });
    const source: NetConnectionInventory = {
      asset_code: cabinet.asset_code, asset_type: 'CABINET', continuations: [],
      trays: [{ id: 't9', no: 9, capacity: 12, positions: [1] }, { id: 't10', no: 10, capacity: 12, positions: [2] }],
      ports: ['P1', 'P2'].map((label, index) => ({
        id: label, label, no: index + 1, type: 'CABINET', direction: 'BIDI', status: 'FREE', fibre: null, eligible: true, reason: null,
      })),
    };
    api.previewConnection.mockImplementation(async request => ({
      source, destination: { ...source, asset_code: 'FDT-FAR', asset_type: 'FDT', trays: [], ports: [] },
      cores: [1, 2].map(n => ({
        fiber_no: n, position: n, colour: n === 1 ? 'Blue' : 'Orange', colour_hex: '#0066ff',
        tube_no: 1, tube_colour: 'Blue', tube_colour_hex: '#0066ff', state: 'available', reusable: false, reason: null, ends: {},
      })),
      usage: { total: 2, available: 2, used: 0, reserved: 0, unavailable: 0 },
      cable_required: true, default_category: null, cable_problem: null, cable_link_type: null, cable_endpoints: null,
      proposals: (request.fiber_nos ?? []).map(n => ({ fiber_no: n, source: null, destination: null, source_port_id: null, destination_port_id: null })),
    }));
    const user = userEvent.setup();
    wrap(<AssetInspector kind="asset" id={cabinet.id} {...inspectorProps} />);
    await user.click(await screen.findByRole('button', { name: 'Add connection' }));
    const form = within(screen.getByRole('form', { name: 'Add a connection' }));
    await user.click(form.getByLabelText('CAB-BATCH feeds'));
    await user.type(form.getByLabelText('To device'), 'FAR');
    const nextStage = await form.findByRole('button', { name: /FDT-FAR/ });
    expect(form.queryByRole('button', { name: /ODF-FAR/ })).not.toBeInTheDocument();
    await user.click(nextStage);
    await user.type(form.getByLabelText('Cable'), 'CBL');
    await user.click(await form.findByRole('button', { name: /CBL-BATCH/ }));
    await user.click(await form.findByRole('checkbox', { name: 'Core 1 · Blue' }));
    await user.click(form.getByRole('checkbox', { name: 'Core 2 · Orange' }));
    const review = form.getByRole('button', { name: 'Review endpoint assignments' });
    await waitFor(() => expect(review).toBeEnabled());
    await user.click(review);
    await user.click(form.getByText('Batch assign · CAB-BATCH'));
    await user.click(form.getByRole('checkbox', { name: 'Tray 10 · Position 2' }));
    await user.click(form.getByRole('checkbox', { name: 'Tray 9 · Position 1' }));
    await user.click(form.getByRole('checkbox', { name: 'P2' }));
    await user.click(form.getByRole('checkbox', { name: 'P1' }));
    await user.click(form.getByRole('button', { name: 'Apply to CAB-BATCH' }));
    const rows = within(form.getByRole('table', { name: 'Selected tray positions and ports' })).getAllByRole('row');
    expect(rows[1]).toHaveTextContent('Tray 10 · Position 2 · Port P2');
    expect(rows[2]).toHaveTextContent('Tray 9 · Position 1 · Port P1');
  });

  it('shows the status; a fault, a repair or retirement is proposed in a change set, not set here (chunk 5.5)', async () => {
    api.get.mockResolvedValue(ASSET);
    const user = userEvent.setup();
    wrap(<AssetInspector kind="asset" id={ASSET.id} {...inspectorProps} />);
    await screen.findByText('In service');
    expect(screen.queryByLabelText('New status')).toBeNull();
    expect(screen.queryByRole('button', { name: 'Change status' })).toBeNull();
    await user.click(screen.getByRole('tab', { name: 'Maintenance' }));
    await user.click(screen.getByRole('button', { name: 'Propose a change' }));
    const form = screen.getByRole('form', { name: 'Propose a change' });
    expect(within(within(form).getByLabelText('Change')).getAllByRole('option').map(o => o.textContent)).toEqual([
      'Faulty (a fault)', 'New output ports', 'Replace with another type', 'Move', 'Retire (out of service)']);
    expect(api.update).not.toHaveBeenCalled();
  });

  it('edits details from the catalogue and keeps what it does not know', async () => {
    api.get.mockResolvedValue(ASSET);
    api.update.mockResolvedValue({ ...ASSET, attributes: { ...ASSET.attributes, number_customer: '9' } });
    const user = userEvent.setup();
    wrap(<AssetInspector kind="asset" id={ASSET.id} {...inspectorProps} />);
    await user.click(await screen.findByRole('tab', { name: 'Details' }));
    await user.click(screen.getByRole('button', { name: 'Edit details' }));
    const form = screen.getByRole('form', { name: 'Edit details' });
    await user.type(within(form).getByLabelText('Customers served'), '9');
    await user.clear(within(form).getByLabelText('In use'));
    await user.type(within(form).getByLabelText('In use'), '9');
    await user.click(within(form).getByRole('button', { name: 'Save details' }));
    expect(api.update).toHaveBeenCalledWith(ASSET.id, {
      name: 'SPL-ALN-02', description: null, used_capacity: 9,           // capacity: through a change set (5.5)
      attributes: {
        split_ratio: '1:16', splitter_level: 'Second-Level', number_customer: '9',
        legacy_cabinet_asset_id: 'cab-id', legacy_cabinet_code: 'CAB-ALN-01',
      },
    });
  });

  it('checks capacity before sending', async () => {
    api.get.mockResolvedValue(ASSET);
    const user = userEvent.setup();
    wrap(<AssetInspector kind="asset" id={ASSET.id} {...inspectorProps} />);
    await user.click(await screen.findByRole('tab', { name: 'Details' }));
    await user.click(screen.getByRole('button', { name: 'Edit details' }));
    await user.type(screen.getByLabelText('In use'), '40');
    await user.click(screen.getByRole('button', { name: 'Save details' }));
    expect(screen.getByRole('alert')).toHaveTextContent('In use cannot be more than output ports');
    expect(api.update).not.toHaveBeenCalled();
  });

  it('says so when the asset is gone', async () => {
    api.get.mockRejectedValue(Object.assign(new Error('Not found'), { status: 404 }));
    wrap(<AssetInspector kind="asset" id="x" {...inspectorProps} />);
    expect(await screen.findByRole('alert')).toHaveTextContent(/no longer in the live network/);
  });
});

const CABLE: NetCable = {
  id: 'c1', asset_code: 'DRP-0007', cable_category: 'DROP', name: null, description: null,
  lifecycle_status: 'ACTIVE', creation_method: 'IMPORTED', route_method: 'IMPORTED', installation_type: 'AERIAL',
  fiber_count: 2, length_m: 70.81, geometry: { type: 'LineString', coordinates: [[3.3538, 6.5992], [3.3542, 6.5987]] },
  midpoint: [3.354, 6.599], bbox: [3.3538, 6.5987, 3.3542, 6.5992],
  source: { id: 'fat', asset_code: 'FAT-0014', asset_type: 'FAT', name: null }, dest: null,
  attributes: { cable_type: 'FLAT_DROP' }, project_id: null, design_id: null, lineage_id: 'l', source_table: null,
  allowed_transitions: ['FAULTY', 'RETIRED'], created_at: '2026-09-25T10:00:00Z', updated_at: '2026-09-25T10:00:00Z',
};

describe('Cable inspector', () => {
  it('shows the route, endpoints and typed details', async () => {
    api.catalogue.mockResolvedValue(CATALOGUE);
    api.getCable.mockResolvedValue(CABLE);
    api.fibres.mockResolvedValue([]);
    const onGoTo = vi.fn();
    const onFitBounds = vi.fn();
    const user = userEvent.setup();
    wrap(<AssetInspector kind="cable" id="c1" {...inspectorProps} onGoTo={onGoTo} onFitBounds={onFitBounds} />);
    expect(await screen.findByRole('heading', { name: 'DRP-0007' })).toBeInTheDocument();
    expect(screen.getByText('Drop cable')).toBeInTheDocument();
    await user.click(screen.getByRole('tab', { name: 'Route' }));
    expect(screen.getByText('71 m')).toBeInTheDocument();
    expect(screen.getByText('As built (imported survey)')).toBeInTheDocument();
    expect(screen.getByText('Not linked')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'FAT-0014' }));
    expect(onGoTo).toHaveBeenCalledWith({ id: 'fat', code: 'FAT-0014' });
    await user.click(screen.getByRole('button', { name: /Zoom to cable/ }));
    expect(onFitBounds).toHaveBeenCalledWith(CABLE.bbox);
    await user.click(screen.getByRole('tab', { name: 'Details' }));
    expect(await screen.findByText('Flat drop')).toBeVisible();
  });
});

// ── Attribute helpers ────────────────────────────────────────

describe('attribute format', () => {
  const pole = CATALOGUE.asset_types[1].attributes;

  it('humanises vocabulary without mangling ratios or codes', () => {
    expect(humaniseOption('CAST_IRON')).toBe('Cast iron');
    expect(humaniseOption('1:16')).toBe('1:16');
    expect(humaniseOption('First-Level')).toBe('First-Level');
    expect(humaniseOption('ADSS')).toBe('ADSS');
    expect(humaniseOption('SC_APC')).toBe('SC APC');
    expect(humaniseOption('FLAT_DROP')).toBe('Flat drop');
    expect(formatField(pole[0], 9)).toBe('9 m');
    expect(formatField(pole[2], false)).toBe('No');
    expect(formatField({ ...pole[1], key: 'cabinet_kind', kind: 'enum' }, 'STREET')).toBe('Outdoor');
  });

  it('merges a draft: blank removes, untouched keeps the stored value, unknown keys survive', () => {
    const stored = { height_m: 9, material: 'CONCRETE', engine_ref: 'x' };
    const draft = { ...toDraft(pole, stored), material: '', existing: 'true' };
    expect(mergeDraft(pole, stored, draft)).toEqual({ height_m: 9, engine_ref: 'x', existing: true });
  });

  it('shows known fields by label and extras separately', () => {
    render(<AttributeView specs={pole} values={{ material: 'CAST_IRON', drum: 'D-12', legacy_x: 'hidden' }} />);
    expect(screen.getByText('Cast iron')).toBeInTheDocument();
    expect(screen.getByText('2 more fields not recorded.')).toBeInTheDocument();
    expect(screen.getByText('Other details')).toBeInTheDocument();
    expect(screen.getByText('Drum')).toBeInTheDocument();
    expect(screen.queryByText('hidden')).not.toBeInTheDocument();
  });
});

// ── Register ─────────────────────────────────────────────────

describe('NetworkRegister', () => {
  it('lists assets, filters on the server and links to the map', async () => {
    api.catalogue.mockResolvedValue(CATALOGUE);
    api.list.mockResolvedValue({ items: [{ ...OLT, asset_type: 'POLE', asset_code: 'POLE-0001' }], total: 1, page: 1, size: 25, total_pages: 1 });
    api.cables.mockResolvedValue({ items: [], total: 0, page: 1, size: 25, total_pages: 1 });
    const user = userEvent.setup();
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter initialEntries={['/infrastructure']}>
          <Routes>
            <Route path="/infrastructure" element={<NetworkRegister />} />
            <Route path="/network" element={<LocationProbe />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(await screen.findAllByText('POLE-0001')).not.toHaveLength(0);
    await user.click(screen.getByRole('combobox', { name: 'Asset type' }));   // the app's listbox select
    await user.click(await screen.findByRole('option', { name: 'Pole' }));
    await waitFor(() => expect(api.list).toHaveBeenLastCalledWith(expect.objectContaining({ type: 'POLE', page: 1 })));
    await user.click(screen.getAllByRole('button', { name: 'Show POLE-0001 on the map' })[0]);
    expect(await screen.findByTestId('location')).toHaveTextContent(`/network?asset=${OLT.id}`);
  });

  it('switches to cables', async () => {
    api.catalogue.mockResolvedValue(CATALOGUE);
    api.list.mockResolvedValue({ items: [], total: 0, page: 1, size: 25, total_pages: 1 });
    api.cables.mockResolvedValue({ items: [], total: 0, page: 1, size: 25, total_pages: 1 });
    const user = userEvent.setup();
    wrap(<MemoryRouter><NetworkRegister /></MemoryRouter>);
    await user.click(screen.getByRole('radio', { name: 'Cables' }));
    expect(await screen.findByText('No network cables yet')).toBeInTheDocument();
  });
});

function LocationProbe() {
  const loc = useLocation();
  return <span data-testid="location">{loc.pathname + loc.search}</span>;
}

// ── Tool rail ────────────────────────────────────────────────

describe('ToolRail', () => {
  function fakeMap() {
    return {
      zoomIn: vi.fn(), zoomOut: vi.fn(), fitBounds: vi.fn(), flyTo: vi.fn(), getZoom: () => 12,
    };
  }

  it('zooms, fits the network and switches basemap', async () => {
    const map = fakeMap();
    const user = userEvent.setup();
    render(
      <MapInstanceProvider value={{ map, basemapHealth: 'ok' } as unknown as MapCtx}>
        <ToolRail bounds={{ bbox: [3.34, 6.59, 3.37, 6.61], feature_count: 9 }} workspace={null} onLocateError={vi.fn()} panelShown onShowPanel={vi.fn()} showCapacity={false} onToggleCapacity={vi.fn()} />
      </MapInstanceProvider>,
    );
    await user.click(screen.getByRole('button', { name: 'Zoom in' }));
    expect(map.zoomIn).toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: 'Fit the whole network' }));
    expect(map.fitBounds).toHaveBeenCalledWith([[3.34, 6.59], [3.37, 6.61]], expect.objectContaining({ maxZoom: 17 }));
    await user.click(screen.getByRole('button', { name: 'Basemap' }));
    await user.click(screen.getByRole('menuitemradio', { name: 'Night map' }));
    expect(useNetworkMapStore.getState().basemap).toBe('dark');
    await waitFor(() => expect(screen.queryByRole('menu')).not.toBeInTheDocument());
  });

  it('cannot fit an empty network', () => {
    render(
      <MapInstanceProvider value={{ map: fakeMap(), basemapHealth: 'ok' } as unknown as MapCtx}>
        <ToolRail bounds={{ bbox: null, feature_count: 0 }} workspace={null} onLocateError={vi.fn()} panelShown onShowPanel={vi.fn()} showCapacity={false} onToggleCapacity={vi.fn()} />
      </MapInstanceProvider>,
    );
    expect(screen.getByRole('button', { name: 'Fit the whole network' })).toBeDisabled();
  });
});

// ── Trace (Phase 3) ──────────────────────────────────────────

type Hop = NetTrace['hops'][number];
const hop = (id: string, code: string, type: Hop['asset']['asset_type'], depth: number, from: string | null,
  via: Hop['via_cable'] = null, conn: Hop['connection_type'] = null): Hop => ({
  asset: { id, asset_code: code, asset_type: type, name: null, lifecycle_status: 'ACTIVE', lng: 3.35, lat: 6.6 },
  depth, from_id: from, connection_type: conn, via_cable: via,
});

const UP: NetTrace = {
  direction: 'upstream', start_id: 's2',
  hops: [
    hop('s2', 'SPL-ALN-02', 'SPLITTER', 0, null),
    hop('s1', 'SPL-ALN-01', 'SPLITTER', 1, 's2', null, 'SPLIT'),
    hop('c1', 'CAB-ALN-01', 'CABINET', 2, 's1', null, 'PATCH'),
    hop('o1', 'OLT-IKJ-01', 'OLT', 3, 'c1', { id: 'f1', asset_code: 'FDR-IKJ-01', cable_category: 'FEEDER', length_m: 377.9 }, 'FEED'),
  ],
  path_ids: ['s2', 's1', 'c1', 'o1'], root: null, reached_root: true, path_length_m: 377.9,
  counts_by_type: {}, customers: 0, truncated: false, geometry: { type: 'FeatureCollection', features: [] },
};

describe('TracePanel', () => {
  const props = {
    loading: false, error: false, typeLabel: (t: string) => t,
    cableLabel: (c: string) => (c === 'FEEDER' ? 'Feeder' : c), onOpen: vi.fn(), onClose: vi.fn(),
  };

  it('lists the path to the OLT with what links each step', async () => {
    const onOpen = vi.fn();
    const user = userEvent.setup();
    render(<TracePanel {...props} onOpen={onOpen} trace={UP} startCode="SPL-ALN-02" direction="upstream" />);
    expect(screen.getByRole('heading', { name: 'Path from SPL-ALN-02 to the OLT' })).toBeInTheDocument();
    expect(screen.getByText('3 steps, 378 m of cable')).toBeInTheDocument();
    expect(screen.getByText('Splitter output, no cable recorded')).toBeInTheDocument();
    expect(screen.getByText('FDR-IKJ-01 (feeder, 378 m)')).toBeInTheDocument();
    expect(screen.getAllByRole('listitem')).toHaveLength(4);
    await user.click(screen.getByRole('button', { name: /OLT-IKJ-01/ }));
    expect(onOpen).toHaveBeenCalledWith('o1');
    expect(screen.queryByText(/No OLT reached/)).not.toBeInTheDocument();
  });

  it('says where the chain stops when no OLT is reached', () => {
    const short: NetTrace = { ...UP, hops: UP.hops.slice(0, 3), path_ids: ['s2', 's1', 'c1'], reached_root: false, path_length_m: null };
    render(<TracePanel {...props} trace={short} startCode="SPL-ALN-02" direction="upstream" />);
    expect(screen.getByRole('status')).toHaveTextContent('No OLT reached. The chain stops at CAB-ALN-01');
  });

  it('counts what is fed downstream', () => {
    const down: NetTrace = { ...UP, direction: 'downstream', path_ids: [], customers: 3, counts_by_type: { SPLITTER: 2, FAT: 1, ONU: 3 } };
    render(<TracePanel {...props} trace={down} startCode="OLT-IKJ-01" direction="downstream" />);
    expect(screen.getByText('3 customers served, 3 assets in all')).toBeInTheDocument();
    expect(screen.getAllByRole('listitem').map(li => li.textContent)).toEqual(['FAT1', 'SPLITTER2', 'ONU3']);
  });
});

// ── Fibres ───────────────────────────────────────────────────

const fibre = (n: number, status: NetFibre['status'] = 'FREE'): NetFibre => ({
  fiber_no: n, tube_no: Math.ceil(n / 12), position: ((n - 1) % 12) + 1,
  colour: n % 12 === 1 ? 'Blue' : 'Orange', colour_hex: '#1F5FD8',
  tube_colour: n > 12 ? 'Orange' : 'Blue', tube_colour_hex: '#F28A1E',
  status, recorded: status !== 'FREE',
});

describe('FibresSection', () => {
  it('shows fibres by tube and records a status', async () => {
    api.fibres.mockResolvedValue(Array.from({ length: 24 }, (_, i) => fibre(i + 1, i === 12 ? 'USED' : 'FREE')));
    api.setFibre.mockResolvedValue(fibre(2, 'FAULTY'));
    const user = userEvent.setup();
    wrap(<FibresSection cableId="c1" statuses={['FREE', 'USED', 'RESERVED', 'FAULTY', 'DARK']} />);
    expect(await screen.findByText('24 fibres, 1 in use. Choose a fibre to record its status.')).toBeInTheDocument();
    expect(screen.getByRole('group', { name: 'Tube 2' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Fibre 2, orange, free' }));
    await user.selectOptions(screen.getByLabelText('Status of fibre 2'), 'FAULTY');
    await user.click(screen.getByRole('button', { name: 'Save' }));
    expect(api.setFibre).toHaveBeenCalledWith('c1', 2, 'FAULTY');
  });

  it('explains a cable with no fibre count', async () => {
    api.fibres.mockResolvedValue([]);
    wrap(<FibresSection cableId="c1" statuses={['FREE']} />);
    expect(await screen.findByText('No fibre count recorded for this cable.')).toBeInTheDocument();
  });
});

// ── Context menu, trace state, capacity toggle ───────────────

describe('MapContextMenu', () => {
  it('is a keyboard menu that runs and closes', async () => {
    const trace = vi.fn();
    const onClose = vi.fn();
    const user = userEvent.setup();
    render(<MapContextMenu title="FAT-0014" x={10} y={10} onClose={onClose} actions={[
      { id: 'details', label: 'Show details', icon: 'details', run: vi.fn() },
      { id: 'up', label: 'Trace to OLT', icon: 'up', run: trace },
    ]} />);
    expect(screen.getByRole('menuitem', { name: 'Show details' })).toHaveFocus();
    await user.keyboard('{ArrowDown}{Enter}');
    expect(trace).toHaveBeenCalled();
    expect(onClose).toHaveBeenCalled();
  });
});

describe('trace state', () => {
  it('starts and clears a trace; remembers the capacity view', () => {
    useNetworkMapStore.getState().startTrace('a1', 'downstream');
    expect(useNetworkMapStore.getState().trace).toEqual({ assetId: 'a1', direction: 'downstream' });
    useNetworkMapStore.getState().clearTrace();
    expect(useNetworkMapStore.getState().trace).toBeNull();
    useNetworkMapStore.getState().setShowCapacity(true);
    expect(JSON.parse(localStorage.getItem('opsyn-network-map')!).showCapacity).toBe(true);
  });

  it('toggles capacity rings from the rail', async () => {
    const onToggle = vi.fn();
    const user = userEvent.setup();
    const map = { zoomIn: vi.fn(), zoomOut: vi.fn(), fitBounds: vi.fn(), flyTo: vi.fn(), getZoom: () => 12 };
    render(
      <MapInstanceProvider value={{ map, basemapHealth: 'ok' } as unknown as MapCtx}>
        <ToolRail bounds={undefined} workspace={null} onLocateError={vi.fn()} panelShown onShowPanel={vi.fn()}
          showCapacity onToggleCapacity={onToggle} />
      </MapInstanceProvider>,
    );
    const btn = screen.getByRole('button', { name: 'Hide capacity rings' });
    expect(btn).toHaveAttribute('aria-pressed', 'true');
    await user.click(btn);
    expect(onToggle).toHaveBeenCalled();
  });
});
