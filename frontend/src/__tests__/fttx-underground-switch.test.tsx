// ============================================================
// FTTx designer wizard — Aerial/Underground switch (underground plan Phase 0.5, INT-08 in jsdom):
//   - the deployment choices follow GET /fttx-designer/capabilities, and fall back to aerial only when the
//     server can't be asked
//   - an underground run needs roads and homepasses only; poles become optional
//   - an aerial run still needs poles
// Mocked FTTx API; the browser journey (reload persistence) is a Playwright spec on the dev stack.
// ============================================================

import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import type { FttxCapabilities, FttxDesignRun, FttxDesignRunLayer } from '../api/fttx-designer.api';
import { orgApi } from '../api';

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

beforeEach(() => {
  vi.clearAllMocks();
  vi.spyOn(orgApi, 'getRegions').mockResolvedValue([
    { id: 'r1', name: 'Lagos Operations', code: 'LOS' },
  ]);
});

describe('required layers by deployment type', () => {
  it('drops poles for underground only', () => {
    expect(requiredLayerKeys({ deployment_type: 'underground' })).toEqual(['road', 'homepass']);
    expect(requiredLayerKeys({ deployment_type: 'aerial' })).toEqual(['road', 'homepass', 'pole']);
    expect(requiredLayerKeys({})).toEqual(['road', 'homepass', 'pole']);
    expect(layerKeysInOrder({ deployment_type: 'underground' })).toEqual(['road', 'homepass', 'pole', 'building', 'pickup']);
  });
});

describe('Configuration step', () => {
  it('selects system regions and country-specific subdivisions while keeping saved location names readable', async () => {
    api.getRun.mockResolvedValue(run('draft', { project_code: 'PRJ-2026-0001', country: 'US', state: 'US-CA', region: 'Old Region' }));
    api.listLayers.mockResolvedValue([]);
    api.getCapabilities.mockResolvedValue(UNDERGROUND_ON);
    api.updateRunConfig.mockResolvedValue(run('layers_pending', {}));
    renderWizard();
    await userEvent.click(await screen.findByRole('button', { name: 'Go to Configuration' }));

    const picker = (label: string) => screen.getByLabelText(label, { selector: 'button' });
    const choose = async (label: string, option: string) => {
      await userEvent.click(picker(label));
      await userEvent.click(await screen.findByRole('option', { name: option }));
    };
    expect(await screen.findByText('California')).toBeVisible();
    expect(screen.queryByLabelText('Project / Design Code')).not.toBeInTheDocument();
    expect(picker('Region')).toHaveTextContent('Old Region');
    await choose('Country', 'Nigeria');
    expect(picker('State')).toHaveTextContent('Select a state or province');
    await choose('State', 'Lagos');
    await choose('Region', 'Lagos Operations');
    await userEvent.click(screen.getByRole('button', { name: 'Save & Continue' }));
    await waitFor(() => expect(api.updateRunConfig).toHaveBeenCalledWith('run1', {
      name: 'Switch',
      config: expect.objectContaining({ project_code: 'PRJ-2026-0001', country: 'Nigeria', state: 'Lagos', region: 'Lagos Operations' }),
    }));
  });

  it('shows network settings for the selected deployment and saves the choice', async () => {
    api.getRun.mockResolvedValue(run('draft', {}));
    api.listLayers.mockResolvedValue([]);
    api.getCapabilities.mockResolvedValue(UNDERGROUND_ON);
    api.updateRunConfig.mockResolvedValue(run('layers_pending', { deployment_type: 'underground' }));
    renderWizard();
    const projectName = await screen.findByLabelText('Project Name');

    const sections = screen.getAllByRole('button').map(button => button.textContent)
      .filter(title => ['Project identity', 'Mode of deployment', 'Architecture', 'Optical'].includes(title ?? ''));
    expect(sections).toEqual(['Project identity', 'Mode of deployment', 'Architecture', 'Optical']);
    expect(screen.queryByLabelText('Run name')).not.toBeInTheDocument();
    expect(projectName).toHaveValue('Switch');
    await userEvent.clear(projectName);
    await userEvent.type(projectName, 'Kokona Phase 1');
    expect(screen.getByRole('button', { name: 'Aerial network' })).toHaveAttribute('aria-expanded', 'true');
    expect(screen.queryByRole('button', { name: 'Underground network' })).not.toBeInTheDocument();

    const selectMode = async (mode: string) => {
      await userEvent.click(screen.getByLabelText('Deployment mode', { selector: 'button' }));
      const option = await screen.findByRole('option', { name: mode });
      await waitFor(() => expect(option).not.toHaveAttribute('aria-disabled', 'true'));
      await userEvent.click(option);
    };
    await userEvent.click(screen.getByRole('button', { name: 'Aerial network' }));
    await selectMode('Underground');
    expect(screen.getByRole('button', { name: 'Underground network' })).toHaveAttribute('aria-expanded', 'true');
    expect(screen.queryByRole('button', { name: 'Aerial network' })).not.toBeInTheDocument();
    await selectMode('Aerial');
    expect(screen.getByRole('button', { name: 'Aerial network' })).toHaveAttribute('aria-expanded', 'true');
    expect(screen.queryByRole('button', { name: 'Underground network' })).not.toBeInTheDocument();
    await selectMode('Underground');
    await userEvent.click(screen.getByRole('button', { name: 'Save & Continue' }));
    await waitFor(() => expect(api.updateRunConfig).toHaveBeenCalledWith('run1', {
      name: 'Kokona Phase 1',
      config: expect.objectContaining({ project_name: 'Kokona Phase 1', deployment_type: 'underground' }),
    }));
  });

  it('offers aerial only when the server can not be asked', async () => {
    api.getRun.mockResolvedValue(run('draft', {}));
    api.listLayers.mockResolvedValue([]);
    api.getCapabilities.mockRejectedValue({ detail: 'offline' });
    renderWizard();
    await userEvent.click(await screen.findByLabelText('Deployment mode', { selector: 'button' }));
    expect(await screen.findByRole('option', { name: 'Underground' })).toHaveAttribute('aria-disabled', 'true');
    expect(screen.getByRole('option', { name: 'Aerial' })).not.toHaveAttribute('aria-disabled', 'true');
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
    await userEvent.click(screen.getByRole('button', { name: /Save and Continue/ }));
    expect(await screen.findByRole('button', { name: 'Run Design' })).toBeInTheDocument();
    expect(screen.getByText('Underground')).toBeInTheDocument();
    expect(screen.queryByText('Aerial box-to-box path')).not.toBeInTheDocument();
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
