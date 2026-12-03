// ============================================================
// FTTx designer wizard — Upload Layers: the customer-count field saves
// consistently, readiness never navigates by itself, and Save and Continue
// advances only on authoritative saved state. Mocked FTTx API acting as a
// tiny in-memory server.
// ============================================================

import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { orgApi } from '../api';
import type { FttxDesignRun, FttxDesignRunLayer } from '../api/fttx-designer.api';

vi.mock('../api/fttx-designer.api', async (importOriginal) => {
  const real = await importOriginal<typeof import('../api/fttx-designer.api')>();
  return {
    ...real,
    fttxDesignerApi: {
      getRun: vi.fn(), listLayers: vi.fn(), updateRunConfig: vi.fn(), uploadLayer: vi.fn(), executeRun: vi.fn(),
    },
    readGeoJsonFile: vi.fn(),
  };
});

import { fttxDesignerApi, readGeoJsonFile } from '../api/fttx-designer.api';
import FttxDesignerWizardPage from '../pages/fttx-designer/FttxDesignerWizardPage';

const api = vi.mocked(fttxDesignerApi);
const METADATA = { project_name: 'Kokona Estate', project_code: 'KOK-01', region: 'North Central', state: 'Nasarawa', country: 'Nigeria', coverage_pct: 90 };
type Stats = NonNullable<FttxDesignRunLayer['property_stats']>;

const layer = (layer_key: FttxDesignRunLayer['layer_key'], property_stats: Stats = {}): FttxDesignRunLayer => ({
  id: `l-${layer_key}`, run_id: 'run1', layer_key, original_filename: `${layer_key}.geojson`, feature_count: 4,
  uploaded_at: '2026-11-07T10:00:00Z', property_keys: Object.keys(property_stats), property_stats,
});
const HOMEPASS_STATS: Stats = {
  units: { numeric: 3, zero: 1, missing: 0, invalid: 0 },
  households: { numeric: 2, zero: 0, missing: 1, invalid: 1 },
  label: { numeric: 0, zero: 0, missing: 0, invalid: 4 },   // text only
};

let server: { run: FttxDesignRun; layers: FttxDesignRunLayer[] };
const clone = <T,>(v: T): T => JSON.parse(JSON.stringify(v));

function baseRun(config: Record<string, unknown>): FttxDesignRun {
  return {
    id: 'run1', tenant_id: 't', name: 'Phase 1', status: 'ready', config, progress_pct: 0, progress_message: null,
    error_message: null, celery_task_id: null, result_summary: null, created_by: null, created_at: '', updated_at: '',
    started_at: null, completed_at: null, uploaded_layer_keys: ['road', 'homepass', 'pole'],
  };
}

/** A save the test resolves (or fails) by hand. */
type Gate = { value: string; release: () => void; fail: (message: string) => void };
let gates: Gate[] = [];
let holdSaves = false;

function serve(config: Record<string, unknown>, homepass: Stats = HOMEPASS_STATS) {
  server = { run: baseRun(config), layers: [layer('road'), layer('homepass', homepass), layer('pole')] };
  api.getRun.mockImplementation(async () => clone(server.run));
  api.listLayers.mockImplementation(async () => clone(server.layers));
  api.updateRunConfig.mockImplementation((_id, payload) => new Promise((resolve, reject) => {
    const apply = () => {
      // Backend contract: an omitted name keeps the stored one.
      server.run = { ...server.run, config: payload.config, ...('name' in payload ? { name: payload.name ?? null } : {}) };
      resolve({ ...clone(server.run), uploaded_layer_keys: [] });
    };
    if (!holdSaves) return apply();
    gates.push({ value: String(payload.config.homepass_field_name), release: apply, fail: m => reject({ detail: m }) });
  }));
}

function renderWizard() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={['/fttx-designer/run1']}>
        <Routes><Route path="/fttx-designer/:runId" element={<FttxDesignerWizardPage />} /></Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const fieldTrigger = () => screen.getByRole('combobox', { name: /Homepass Field/ });
const continueButton = () => screen.getByRole('button', { name: /Save and Continue/ });
async function choose(option: string) {
  await userEvent.click(await screen.findByRole('combobox', { name: /Homepass Field/ }));
  await userEvent.click(within(await screen.findByRole('listbox')).getByRole('option', { name: option }));
}

beforeEach(() => {
  vi.clearAllMocks();
  vi.spyOn(orgApi, 'getRegions').mockResolvedValue([]);
  gates = [];
  holdSaves = false;
});

describe('Upload Layers', () => {
  it('stays on Upload Layers for a ready run until Save and Continue is clicked', async () => {
    serve({ ...METADATA, homepass_field_name: 'units' });
    renderWizard();
    expect(await screen.findByText('Input layers')).toBeInTheDocument();
    expect(screen.queryByText('Run Design', { exact: false })).not.toBeInTheDocument();
    await waitFor(() => expect(continueButton()).toBeEnabled());
  });

  it('offers only numeric fields and saves the choice without touching name or metadata', async () => {
    serve({ ...METADATA, homepass_field_name: 'units' });
    renderWizard();
    await userEvent.click(await screen.findByRole('combobox', { name: /Homepass Field/ }));
    const listbox = await screen.findByRole('listbox');
    expect(within(listbox).queryByRole('option', { name: 'label' })).not.toBeInTheDocument();
    await userEvent.click(within(listbox).getByRole('option', { name: 'households' }));

    await waitFor(() => expect(server.run.config.homepass_field_name).toBe('households'));
    const payload = api.updateRunConfig.mock.calls[0][1];
    expect('name' in payload).toBe(false);
    expect(server.run.name).toBe('Phase 1');
    expect(server.run.config).toMatchObject(METADATA);
    // Mixed data is reported, not presented as complete demand.
    expect(await screen.findByText(/2 of 4 homepass features have no numeric value in "households"/)).toBeInTheDocument();
  });

  it('shows Review with the exact persisted field after an explicit continue', async () => {
    serve({ ...METADATA, homepass_field_name: 'units' });
    renderWizard();
    await choose('households');
    await waitFor(() => expect(continueButton()).toBeEnabled());
    await userEvent.click(continueButton());
    expect(await screen.findByText(/Run Design/)).toBeInTheDocument();
    const row = screen.getByText('Homepass Field').parentElement!;
    expect(within(row).getByText('households')).toBeInTheDocument();
    expect(screen.getByText('KOK-01')).toBeInTheDocument();
    expect(screen.getByText('Nasarawa')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Architecture' })).toBeInTheDocument();
    expect(screen.getByText('PCC (box-to-box cascading)')).toBeInTheDocument();
    expect(screen.getByText(/64 customers\/FDT/)).toBeInTheDocument();
    expect(screen.getByText('Road network')).toBeInTheDocument();
    expect(screen.queryByText('Optical Trace')).not.toBeInTheDocument();
  });

  it('cannot continue while the field save is pending, and the newest of rapid choices wins', async () => {
    serve({ ...METADATA, homepass_field_name: 'units' });
    holdSaves = true;
    renderWizard();
    await choose('households');
    await waitFor(() => expect(gates).toHaveLength(1));
    await choose('units');      // queued behind the in-flight save
    expect(continueButton()).toBeDisabled();

    gates[0].release();          // the older save finishes first
    await waitFor(() => expect(gates).toHaveLength(2));
    expect(continueButton()).toBeDisabled();
    gates[1].release();
    await waitFor(() => expect(continueButton()).toBeEnabled());
    expect(server.run.config.homepass_field_name).toBe('units');
    expect(fieldTrigger()).toHaveAccessibleName(/units/);
  });

  it('skips a superseded choice that was never sent', async () => {
    serve({ ...METADATA, homepass_field_name: 'units' });
    holdSaves = true;
    renderWizard();
    await choose('households');
    await waitFor(() => expect(gates).toHaveLength(1));
    await choose('units');
    await choose('households');
    gates[0].release();
    await waitFor(() => expect(gates).toHaveLength(2));
    expect(gates.map(g => g.value)).toEqual(['households', 'households']);
    gates[1].release();
    await waitFor(() => expect(continueButton()).toBeEnabled());
    expect(server.run.config.homepass_field_name).toBe('households');
  });

  it('after a failed save shows the persisted field and an error, never the unsaved one', async () => {
    serve({ ...METADATA, homepass_field_name: 'units' });
    holdSaves = true;
    renderWizard();
    await choose('households');
    await waitFor(() => expect(gates).toHaveLength(1));
    gates[0].fail('Server unavailable');
    expect(await screen.findByText(/Not saved: Server unavailable/)).toBeInTheDocument();
    expect(fieldTrigger()).toHaveAccessibleName(/units/);
    expect(server.run.config.homepass_field_name).toBe('units');
    await waitFor(() => expect(continueButton()).toBeEnabled());   // the persisted field is valid
  });

  it('blocks continuing when the saved field is not on a replaced homepass layer', async () => {
    serve({ ...METADATA, homepass_field_name: 'units' }, { customers: { numeric: 4, zero: 0, missing: 0, invalid: 0 } });
    renderWizard();
    expect(await screen.findByText(/The saved field "units" is not on the current homepass layer/)).toBeInTheDocument();
    expect(continueButton()).toBeDisabled();
    await choose('customers');
    await waitFor(() => expect(continueButton()).toBeEnabled());
  });

  it('uses the engine default "Name" when the layer has it as a numeric field', async () => {
    serve({ ...METADATA }, { Name: { numeric: 4, zero: 0, missing: 0, invalid: 0 } });
    renderWizard();
    await waitFor(() => expect(continueButton()).toBeEnabled());
    expect(fieldTrigger()).toHaveAccessibleName(/Name/);
  });

  it('re-checks the server on continue and stays put if a required layer is gone', async () => {
    serve({ ...METADATA, homepass_field_name: 'units' });
    renderWizard();
    await waitFor(() => expect(continueButton()).toBeEnabled());
    server.layers = server.layers.filter(l => l.layer_key !== 'pole');   // changed elsewhere
    await userEvent.click(continueButton());
    expect(await screen.findByText('Upload Poles first.')).toBeInTheDocument();
    expect(screen.getByText('Input layers')).toBeInTheDocument();
  });

  it('Configuration step blocks saving a malformed hidden optical object until explicitly reset', async () => {
    serve({ ...METADATA, homepass_field_name: 'units', optical_splitter_library: '{broken' });
    renderWizard();
    await userEvent.click(await screen.findByRole('button', { name: 'Go to Configuration' }));
    const save = screen.getByRole('button', { name: 'Save & Continue' });
    expect(save).toBeDisabled();
    await userEvent.click(screen.getByRole('button', { name: 'Use the standard optical splitter library' }));
    expect(save).toBeEnabled();
    await userEvent.click(save);
    await waitFor(() => expect(server.run.config.optical_splitter_library).toMatchObject({ '1x9': { outputs: 9 } }));
    expect(server.run.config).toMatchObject({ ...METADATA, homepass_field_name: 'units' });
    expect(server.run.name).toBe(METADATA.project_name);
  });

  it('the final required upload makes the run ready but leaves the user on Upload Layers', async () => {
    serve({ ...METADATA, homepass_field_name: 'units' });
    server.layers = server.layers.filter(l => l.layer_key !== 'pole');
    server.run = { ...server.run, status: 'layers_pending' };
    vi.mocked(readGeoJsonFile).mockResolvedValue({ type: 'FeatureCollection', features: [] });
    api.uploadLayer.mockImplementation(async () => {
      server.layers = [...server.layers, layer('pole')];
      server.run = { ...server.run, status: 'ready' };
      return layer('pole');
    });
    renderWizard();
    await screen.findByText('Input layers');
    expect(continueButton()).toBeDisabled();
    const input = screen.getByLabelText('Upload Poles');
    await userEvent.upload(input, new File(['{}'], 'poles.geojson', { type: 'application/geo+json' }));
    await waitFor(() => expect(continueButton()).toBeEnabled());
    expect(screen.getByText('Input layers')).toBeInTheDocument();
    expect(screen.queryByText(/Run Design/)).not.toBeInTheDocument();
    // Optional uploads stay available before continuing.
    expect(screen.getByRole('button', { name: /Choose file for Buildings/ })).toBeEnabled();
  });
});
