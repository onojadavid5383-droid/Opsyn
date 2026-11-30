// ============================================================
// FTTx designer wizard — Aerial/Underground switch (underground plan Phase 0.5, INT-08 in jsdom):
//   - the deployment note follows GET /fttx-designer/capabilities, and falls back to aerial only when the
//     server can't be asked
//   - an underground run needs roads and homepasses only; poles become optional
//   - an aerial run still needs poles
// Mocked FTTx API; the browser journey (reload persistence) is a Playwright spec on the dev stack.
// ============================================================

import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import type { FttxCapabilities, FttxDesignRun, FttxDesignRunLayer } from '../api/fttx-designer.api';

vi.mock('../api/fttx-designer.api', async (importOriginal) => {
  const real = await importOriginal<typeof import('../api/fttx-designer.api')>();
  return {
    ...real,
    fttxDesignerApi: { getRun: vi.fn(), listLayers: vi.fn(), updateRunConfig: vi.fn(), getCapabilities: vi.fn(), uploadSurvey: vi.fn() },
  };
});

import { fttxDesignerApi, layerKeysInOrder, requiredLayerKeys } from '../api/fttx-designer.api';
import FttxDesignerWizardPage from '../pages/fttx-designer/FttxDesignerWizardPage';

const api = vi.mocked(fttxDesignerApi);

const layer = (layer_key: FttxDesignRunLayer['layer_key']): FttxDesignRunLayer => ({
  id: `l-${layer_key}`, run_id: 'run1', layer_key, original_filename: `${layer_key}.geojson`, feature_count: 4,
  uploaded_at: '2026-11-27T10:00:00Z', property_keys: ['Name'],
  property_stats: layer_key === 'homepass' ? { Name: { numeric: 4, zero: 0, missing: 0, invalid: 0 } } : {},
});

function run(status: FttxDesignRun['status'], config: Record<string, unknown>): FttxDesignRun {
  return {
    id: 'run1', tenant_id: 't', name: 'Switch', status, config, progress_pct: 0, progress_message: null,
    error_message: null, celery_task_id: null, result_summary: null, created_by: null, created_at: '', updated_at: '',
    started_at: null, completed_at: null, uploaded_layer_keys: [],
  };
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

const UNDERGROUND_ON: FttxCapabilities = { available_deployments: ['aerial', 'underground'], max_run_homepasses: 15000,
  required_layers: { aerial: ['homepass', 'pole', 'road'], underground: ['homepass', 'road'] } };

beforeEach(() => { vi.clearAllMocks(); });

describe('required layers by deployment type', () => {
  it('drops poles for underground only', () => {
    expect(requiredLayerKeys({ deployment_type: 'underground' })).toEqual(['road', 'homepass']);
    expect(requiredLayerKeys({ deployment_type: 'aerial' })).toEqual(['road', 'homepass', 'pole']);
    expect(requiredLayerKeys({})).toEqual(['road', 'homepass', 'pole']);
    expect(layerKeysInOrder({ deployment_type: 'underground' })).toEqual(['road', 'homepass', 'pole', 'building', 'pickup']);
  });
});

describe('Configuration step', () => {
  it('says underground is available when the server offers it', async () => {
    api.getRun.mockResolvedValue(run('draft', {}));
    api.listLayers.mockResolvedValue([]);
    api.getCapabilities.mockResolvedValue(UNDERGROUND_ON);
    renderWizard();
    expect(await screen.findByText(/Aerial and underground runs are available/)).toBeInTheDocument();
  });

  it('offers aerial only when the server can not be asked', async () => {
    api.getRun.mockResolvedValue(run('draft', {}));
    api.listLayers.mockResolvedValue([]);
    api.getCapabilities.mockRejectedValue({ detail: 'offline' });
    renderWizard();
    expect(await screen.findByText(/currently supports aerial runs/)).toBeInTheDocument();
    expect(screen.queryByText(/Aerial and underground runs are available/)).not.toBeInTheDocument();
  });
});

describe('Upload Layers', () => {
  it('needs only roads and homepasses for an underground run', async () => {
    api.getRun.mockResolvedValue(run('ready', { deployment_type: 'underground', homepass_field_name: 'Name' }));
    api.listLayers.mockResolvedValue([layer('road'), layer('homepass')]);
    renderWizard();
    expect(await screen.findByText('2 of 2 required uploaded')).toBeInTheDocument();
    const poles = screen.getByText('Poles').closest('div')!;
    expect(poles).toHaveTextContent('Optional');
    expect(screen.getByRole('button', { name: /Save and Continue/ })).toBeEnabled();
  });

  it('still needs poles for an aerial run', async () => {
    api.getRun.mockResolvedValue(run('layers_pending', { deployment_type: 'aerial', homepass_field_name: 'Name' }));
    api.listLayers.mockResolvedValue([layer('road'), layer('homepass')]);
    renderWizard();
    expect(await screen.findByText('2 of 3 required uploaded')).toBeInTheDocument();
    expect(screen.getByText('Poles').closest('div')!).toHaveTextContent('Required');
    expect(screen.getByRole('button', { name: /Save and Continue/ })).toBeDisabled();
  });
});

describe('Survey upload (underground only)', () => {
  it('is offered for an underground run and shows what the survey gave, as text', async () => {
    api.getRun.mockResolvedValue(run('ready', { deployment_type: 'underground', homepass_field_name: 'Name' }));
    api.listLayers.mockResolvedValue([layer('road'), layer('homepass')]);
    api.uploadSurvey.mockResolvedValue({
      layer: { ...layer('survey'), original_filename: 'r01.kmz' }, chambers: 5, segments: 4,
      issues: [{ code: 'INVALID_NAMING', severity: 'critical', message: "'<img src=x onerror=alert(1)>' is not a chamber name", placemark: null },
               { code: 'NAME_NORMALISED', severity: 'info', message: 'normalised', placemark: null }],
    });
    renderWizard();
    expect(await screen.findByText('Existing infrastructure survey')).toBeInTheDocument();
    const file = new File(['<kml/>'], 'r01.kmz', { type: 'application/vnd.google-earth.kmz' });
    await userEvent.upload(screen.getByLabelText('Upload Survey'), file);
    expect(api.uploadSurvey).toHaveBeenCalledWith('run1', file);
    expect(await screen.findByText('5 chamber(s) and 4 link(s) read.')).toBeInTheDocument();
    const list = screen.getByRole('list', { name: 'Survey issues' });
    expect(within(list).getAllByRole('listitem')).toHaveLength(1);              // info items are not listed
    expect(within(list).getByText(/<img src=x onerror=alert\(1\)>/)).toBeInTheDocument();   // shown as text
    expect(document.querySelector('img[src="x"]')).toBeNull();
  });

  it('is not offered for an aerial run', async () => {
    api.getRun.mockResolvedValue(run('ready', { deployment_type: 'aerial', homepass_field_name: 'Name' }));
    api.listLayers.mockResolvedValue([layer('road'), layer('homepass'), layer('pole')]);
    renderWizard();
    expect(await screen.findByText('3 of 3 required uploaded')).toBeInTheDocument();
    expect(screen.queryByText('Existing infrastructure survey')).not.toBeInTheDocument();
  });
});
