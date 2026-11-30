// ============================================================
// OPSYN — FttxDesignerWizardPage
// End-to-end flow for one FTTx design run:
//   1. Name & Configuration
//   2. Upload Input Layers (road/homepass/pole required; building/pickup optional)
//   3. Review & Run
//   4. Progress (live poll)
//   5. Results (BOQ / optical summary / log)
//
// Setup stays on Upload Layers until the user explicitly continues.
// The active execution step is derived from the run's own `status` (not separate
// local wizard state) so refreshing the page or coming back to it later
// always resumes at the right place. Steps 1/2/3 remain revisitable
// while status is draft/layers_pending/ready (see the backend gate fix
// in router.py — upload/config edits are allowed through "ready" so a
// bad layer can be replaced without deleting the whole run).
// ============================================================

import { useMemo, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useIsMutating, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  fttxDesignerApi,
  readGeoJsonFile,
  downloadDedReport,
  FTTX_FALLBACK_CAPABILITIES,
  FTTX_TERMINAL_STATUSES,
  layerKeysInOrder,
  requiredLayerKeys,
  type FttxLayerKey,
  type FttxSurveyUpload,
  type FttxDesignRun,
  type FttxDesignRunLayer,
} from '../../api/fttx-designer.api';
import { ArrowLeft, Check, CircleAlert, CircleCheck, FileDown, FileText, MapPinned, Network, RotateCcw, Square, Route, House, UtilityPole, Building2, MapPin, Upload } from 'lucide-react';
import { useUIStore } from '../../store/ui.store';
import { Button, Spinner, Input, Select, Badge } from '../../components/ui';
import { FttxConfigFields } from '../../components/fttx/FttxConfigFields';
import { DEPLOYMENT_OPTIONS, malformedOpticalSettings, settingsFromConfig, settingsToConfig } from '../../components/fttx/fttxSettings';
import { OpticalSettingsRecovery } from '../../components/fttx/OpticalSettingsRecovery';
import { RunAssurancePanel } from '../../components/fttx/RunAssurancePanel';
import { ErrorBoundary } from '../../components/ErrorBoundary';
import type { ApiError } from '../../api/client';
import s from './FttxDesignerWizardPage.module.css';

function useToast() {
  const { addToast } = useUIStore();
  return {
    success: (title: string, message?: string) => addToast({ type: 'success', title, message }),
    error:   (title: string, message?: string) => addToast({ type: 'error',   title, message }),
    info:    (title: string, message?: string) => addToast({ type: 'info',    title, message }),
  };
}

type StepId = 1 | 2 | 3 | 4 | 5;

const LAYER_LABELS: Record<FttxLayerKey, string> = {
  road:     'Roads',
  homepass: 'Homepasses',
  pole:     'Poles',
  building: 'Buildings',
  pickup:   'Pickup Points',
  survey:   'Survey',
};
const LAYER_HINTS: Record<FttxLayerKey, string> = {
  road:     'Line layer — the road network the design routes cable along.',
  homepass: 'Point layer — customer count in a numeric field (e.g. "Name").',
  pole:     'Point layer — aerial attachment structures. Not used by underground runs.',
  building: 'Optional — used for route/crossing avoidance.',
  pickup:   'Optional — feeder pickup point locations; auto-generated if omitted.',
  survey:   'Optional — Google Earth survey (.kml/.kmz) of existing handholes and manholes.',
};


function stepForStatus(run: FttxDesignRun | undefined): StepId {
  if (!run) return 1;
  switch (run.status) {
    case 'draft':
      return Object.keys(run.config ?? {}).length === 0 ? 1 : 2;
    case 'layers_pending':
      return 2;
    case 'ready':
      return 2;
    case 'queued':
    case 'running':
    case 'cancelling':
      return 4;
    case 'completed':
    case 'failed':
    case 'cancelled':
      return 5;
    default:
      return 1;
  }
}

// ── Step indicator ───────────────────────────────────────────
function StepIndicator({ current, canEditSetup, onSelect }: {
  current: StepId;
  canEditSetup: boolean;
  onSelect: (step: StepId) => void;
}) {
  const steps: { id: StepId; label: string }[] = [
    { id: 1, label: 'Configuration' },
    { id: 2, label: 'Upload Layers' },
    { id: 3, label: 'Review & Run' },
    { id: 4, label: 'Progress' },
    { id: 5, label: 'Results' },
  ];
  return (
    <nav className={`${s.stepper} liquid-glass-chip`} aria-label="Design run steps">
      <ol>
        {steps.map((item, index) => (
          <li key={item.id} className={item.id < current ? s.stepComplete : item.id === current ? s.stepCurrent : s.stepUpcoming}
            aria-current={item.id === current ? 'step' : undefined}>
            {canEditSetup && item.id <= 2 ? (
              <button type="button" className={s.stepButton} onClick={() => onSelect(item.id)} aria-label={`Go to ${item.label}`} aria-current={item.id === current ? 'step' : undefined}>
                <span className={s.stepNode}>{item.id < current ? <Check size={15} strokeWidth={2.5} /> : item.id}</span>
                <span className={s.stepLabel}>{item.label}</span>
              </button>
            ) : <>
              <span className={s.stepNode}>{item.id < current ? <Check size={15} strokeWidth={2.5} /> : item.id}</span>
              <span className={s.stepLabel}>{item.label}</span>
            </>}
            {index < steps.length - 1 && <span className={s.stepConnector} aria-hidden="true" />}
          </li>
        ))}
      </ol>
    </nav>
  );
}

// ── Step 1: Name & Configuration ─────────────────────────────
function StepConfig({ run, onSaved }: { run: FttxDesignRun; onSaved: () => void }) {
  const toast = useToast();
  const [name, setName] = useState(run.name ?? '');
  // The settings form is shared with the map's Auto design drawer (components/fttx)
  const [settings, setSettings] = useState(() => settingsFromConfig(run.config));
  // Which deployment types this server runs (underground ships behind a server flag). Until it answers,
  // only aerial is offered; the API refuses the others regardless.
  const capabilities = useQuery({
    queryKey: ['fttx-capabilities'], queryFn: () => fttxDesignerApi.getCapabilities(), staleTime: 5 * 60_000,
  }).data ?? FTTX_FALLBACK_CAPABILITIES;
  const unavailableDeployments = DEPLOYMENT_OPTIONS.map(o => o.value)
    .filter(value => !capabilities.available_deployments.includes(value));
  const deploymentNote = capabilities.available_deployments.includes('underground')
    ? 'Aerial and underground runs are available. Drainage and hybrid are shown for planning but cannot run here yet.'
    : 'The web design engine currently supports aerial runs. Other modes are shown for planning but cannot run here yet.';

  const saveMutation = useMutation({
    mutationFn: () => fttxDesignerApi.updateRunConfig(run.id, {
      name: name.trim() || null,
      config: settingsToConfig(settings, run.config),
    }),
    onSuccess: () => { toast.success('Configuration saved'); onSaved(); },
    onError: (e: ApiError) => toast.error('Could not save configuration', e?.detail ?? (e as unknown as Error).message),
  });

  return (
    <div className={s.configForm}>
      <div className={s.runIdentity}><Input label="Run name" value={name} onChange={setName} placeholder="e.g. Kokona Estate — Phase 1" /></div>
      <FttxConfigFields value={settings} onChange={setSettings}
        unavailableDeployments={unavailableDeployments}
        deploymentNote={deploymentNote} />
      <OpticalSettingsRecovery value={settings} onChange={setSettings} />
      <div className={s.configActions}>
        <Button variant="primary" onClick={() => saveMutation.mutate()} disabled={saveMutation.isPending || malformedOpticalSettings(settings).length > 0}>
          {saveMutation.isPending ? <><Spinner size="xs" /> Saving…</> : 'Save & Continue'}
        </Button>
      </div>
    </div>
  );
}

// ── Step 2: Layer uploads ────────────────────────────────────
function LayerUploadCard({
  run, layerKey, uploaded, onUploaded,
}: {
  run: FttxDesignRun;
  layerKey: FttxLayerKey;
  uploaded?: FttxDesignRunLayer;
  onUploaded: () => Promise<unknown>;
}) {
  const toast = useToast();
  const fileRef = useRef<HTMLInputElement>(null);
  const [fileName, setFileName] = useState<string | null>(uploaded?.original_filename ?? null);

  const uploadMutation = useMutation({
    mutationKey: ['fttx-layer-edit', run.id],
    mutationFn: async (file: File) => {
      const geojson = await readGeoJsonFile(file);
      return fttxDesignerApi.uploadLayer(run.id, layerKey, geojson, file.name);
    },
    // Returning the refetch keeps this upload pending until the run and its
    // layers (readiness, homepass fields) are reloaded from the server.
    onSuccess: (layer) => {
      toast.success(`${LAYER_LABELS[layerKey]} uploaded`, `${layer.feature_count ?? 0} feature(s)`);
      return onUploaded();
    },
    onError: (e: ApiError | Error) => {
      toast.error(`Could not upload ${LAYER_LABELS[layerKey]}`, (e as ApiError)?.detail ?? e.message);
      setFileName(uploaded?.original_filename ?? null);
    },
  });

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    setFileName(f.name);
    uploadMutation.mutate(f);
    e.target.value = '';
  };

  const isRequired = requiredLayerKeys(run.config).includes(layerKey);
  const inputId = `fttx-layer-upload-${layerKey}`;

  const Icon = { road: Route, homepass: House, pole: UtilityPole, building: Building2, pickup: MapPin, survey: MapPinned }[layerKey];
  const error = uploadMutation.error as ApiError | Error | null;
  return (
    <div className={s.uploadRow} data-uploaded={Boolean(uploaded)} aria-busy={uploadMutation.isPending}>
      <span className={s.uploadIcon}><Icon size={19} strokeWidth={1.6} aria-hidden="true" /></span>
      <div className={s.uploadDetails}>
        <div className={s.uploadTitle}><strong>{LAYER_LABELS[layerKey]}</strong><span className={s.uploadRequirement}>{isRequired ? 'Required' : 'Optional'}</span></div>
        <p className={s.uploadHint}>{LAYER_HINTS[layerKey]}</p>
        {(fileName || uploaded?.original_filename) && <div className={s.uploadFile} aria-live="polite">
          {uploaded && !uploadMutation.isPending ? <CircleCheck size={13} aria-hidden="true" /> : <FileText size={13} aria-hidden="true" />}
          <span>{fileName || uploaded?.original_filename}</span>
          {uploaded?.feature_count != null && !uploadMutation.isPending && <small>{uploaded.feature_count.toLocaleString()} features</small>}
        </div>}
        {error && <p className={s.uploadError} role="alert">{(error as ApiError).detail ?? error.message}</p>}
      </div>
      <input ref={fileRef} type="file" accept=".json,.geojson,application/geo+json,application/json" onChange={handleChange} hidden id={inputId} aria-label={`Upload ${LAYER_LABELS[layerKey]}`} />
      <Button className={s.uploadButton} variant="secondary" size="sm" disabled={uploadMutation.isPending} onClick={() => fileRef.current?.click()} aria-label={`${uploaded ? 'Replace' : 'Choose file for'} ${LAYER_LABELS[layerKey]}`}>
        {uploadMutation.isPending ? <><Spinner size="xs" /> Uploading...</> : <><Upload size={14} aria-hidden="true" />{uploaded ? 'Replace' : 'Choose file'}</>}
      </Button>
    </div>
  );
}

// The engine's FTTXConfig.homepass_field_name default.
const ENGINE_HOMEPASS_FIELD = 'Name';
const runKey = (runId: string) => ['fttx-designer', 'run', runId];

/** The customer-count field the run would execute with, checked against the
 * current homepass upload. Only fields holding numbers are offered (the
 * engine reads anything else as 0 customers); a saved field that the
 * current layer no longer has is invalid, never silently replaced. */
function homepassFieldState(run: FttxDesignRun, layer: FttxDesignRunLayer | undefined) {
  const configured = String(run.config.homepass_field_name ?? '').trim() || null;
  const effective = configured ?? ENGINE_HOMEPASS_FIELD;
  const keys = layer?.property_keys ?? [];
  const stats = layer?.property_stats;
  const options = stats
    ? Object.keys(stats).filter(k => stats[k].numeric + stats[k].zero > 0).sort()
    : keys;
  const textOnly = stats ? Object.keys(stats).filter(k => !options.includes(k)) : [];
  let problem: string | null = null;
  if (layer && !options.includes(effective)) {
    if (!(stats ? effective in stats : keys.includes(effective))) {
      problem = configured
        ? `The saved field "${configured}" is not on the current homepass layer. Choose the field holding the customer count.`
        : 'Choose the field holding the customer count.';
    } else {
      problem = `"${effective}" holds no numeric customer counts. Choose a numeric field.`;
    }
  }
  const s = stats?.[effective];
  const unusable = s ? s.missing + s.invalid : 0;
  const note = !problem && s && unusable > 0
    ? `${unusable} of ${s.numeric + s.zero + unusable} homepass features have no numeric value in "${effective}"; they will count as 0 customers.`
    : null;
  return { configured, effective, options, textOnly, problem, note, valid: Boolean(layer) && !problem };
}

// Field on the homepass layer that holds the customer count. Changes are
// written one at a time, newest last: a superseded selection is skipped, so
// an older choice can never land after a newer one. The visible value is
// the pending choice while it saves, otherwise the persisted one.
function HomepassFieldSelector({ run, homepassLayer }: { run: FttxDesignRun; homepassLayer: FttxDesignRunLayer }) {
  const toast = useToast();
  const queryClient = useQueryClient();
  const field = homepassFieldState(run, homepassLayer);
  const options = field.options;
  const [pendingValue, setPendingValue] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const latest = useRef<string | null>(null);
  const queue = useRef<Promise<unknown>>(Promise.resolve());

  const saveMutation = useMutation({
    mutationKey: ['fttx-layer-edit', run.id],
    mutationFn: (value: string) => {
      latest.current = value;
      const job = queue.current.then(async () => {
        if (latest.current !== value) return;   // superseded before it was sent
        const current = queryClient.getQueryData<FttxDesignRun>(runKey(run.id)) ?? run;
        const saved = await fttxDesignerApi.updateRunConfig(run.id, {
          config: { ...current.config, homepass_field_name: value },
        });
        queryClient.setQueryData<FttxDesignRun>(runKey(run.id), old =>
          old ? { ...saved, uploaded_layer_keys: old.uploaded_layer_keys } : saved);
      });
      queue.current = job.catch(() => undefined);
      return job;
    },
    onSuccess: (_data, value) => { if (latest.current === value) toast.success('Homepass field saved'); },
    onError: (e: ApiError, value) => {
      if (latest.current !== value) return;
      const detail = e?.detail ?? (e as unknown as Error).message ?? 'request failed';
      setSaveError(`Not saved: ${detail}. The saved field is shown.`);
      toast.error('Could not save homepass field', detail);
    },
    onSettled: (_data, _error, value) => { if (latest.current === value) setPendingValue(null); },
  });

  const handleChange = (value: string) => {
    if (!value) return;
    setPendingValue(value);
    setSaveError(null);
    saveMutation.mutate(value);
  };

  if (options.length === 0) {
    return (
      <div style={{
        fontSize: 12, color: 'var(--chalk3)', background: 'var(--surface2)',
        border: '1px solid var(--border)', borderRadius: 8, padding: '10px 14px', marginTop: -4,
      }}>
        No numeric attribute fields found on the uploaded homepass layer — each feature needs a
        numeric "properties" value for the customer count.
      </div>
    );
  }

  const value = pendingValue ?? (field.valid ? field.effective : '');

  return (
    <Select
      label="Homepass Field"
      value={value}
      onChange={handleChange}
      options={options.map(k => ({ label: k, value: k }))}
      placeholder="Select the field holding the customer count…"
      error={pendingValue ? undefined : (saveError ?? field.problem ?? undefined)}
      hint={
        pendingValue
          ? 'Saving…'
          : field.note ?? `Which numeric property on the uploaded homepass layer holds the customer count${
              field.textOnly.length ? ` (${field.textOnly.length} text-only field${field.textOnly.length === 1 ? '' : 's'} hidden)` : ''
            }.`
      }
      required
    />
  );
}

// Underground runs only: the existing-infrastructure survey. The server parses and checks the file;
// the card shows what it gave (chambers, links) and every issue, as plain text.
function SurveyUploadCard({
  run, uploaded, onUploaded,
}: {
  run: FttxDesignRun;
  uploaded?: FttxDesignRunLayer;
  onUploaded: () => Promise<unknown>;
}) {
  const toast = useToast();
  const fileRef = useRef<HTMLInputElement>(null);
  const [result, setResult] = useState<FttxSurveyUpload | null>(null);
  const upload = useMutation({
    mutationKey: ['fttx-layer-edit', run.id],
    mutationFn: (file: File) => fttxDesignerApi.uploadSurvey(run.id, file),
    onSuccess: (out) => {
      setResult(out);
      toast.success('Survey uploaded', `${out.chambers} chamber(s), ${out.segments} link(s)`);
      return onUploaded();
    },
    onError: (e: ApiError | Error) => toast.error('Could not upload the survey', (e as ApiError)?.detail ?? e.message),
  });
  const error = upload.error as ApiError | Error | null;
  const issues = result?.issues.filter(i => i.severity !== 'info') ?? [];
  return (
    <div className={s.uploadRow} data-uploaded={Boolean(uploaded)} aria-busy={upload.isPending}>
      <span className={s.uploadIcon}><MapPinned size={19} strokeWidth={1.6} aria-hidden="true" /></span>
      <div className={s.uploadDetails}>
        <div className={s.uploadTitle}><strong>Existing infrastructure survey</strong><span className={s.uploadRequirement}>Optional</span></div>
        <p className={s.uploadHint}>{LAYER_HINTS.survey}</p>
        {uploaded && <div className={s.uploadFile} aria-live="polite"><CircleCheck size={13} aria-hidden="true" />
          <span>{uploaded.original_filename ?? 'survey'}</span>
          {uploaded.feature_count != null && <small>{uploaded.feature_count.toLocaleString()} placemarks</small>}</div>}
        {result && <p className={s.uploadHint} aria-live="polite">{result.chambers} chamber(s) and {result.segments} link(s) read.</p>}
        {issues.length > 0 && <ul aria-label="Survey issues">
          {issues.map((issue, index) => <li key={index}><Badge variant={issue.severity === 'critical' ? 'danger' : 'warning'}>{issue.severity}</Badge> {issue.message}</li>)}
        </ul>}
        {error && <p className={s.uploadError} role="alert">{(error as ApiError).detail ?? error.message}</p>}
      </div>
      <input ref={fileRef} id={`fttx-survey-upload-${run.id}`} type="file" accept=".kml,.kmz" hidden aria-label="Upload Survey"
        onChange={e => { const f = e.target.files?.[0]; if (f) upload.mutate(f); e.target.value = ''; }} />
      <Button variant="secondary" onClick={() => fileRef.current?.click()} disabled={upload.isPending}>
        {upload.isPending ? <><Spinner size="xs" /> Uploading…</> : <><Upload size={14} aria-hidden="true" /> {uploaded ? 'Replace' : 'Upload'}</>}
      </Button>
    </div>
  );
}

function StepLayers({
  run, layers, onContinue,
}: {
  run: FttxDesignRun;
  layers: FttxDesignRunLayer[];
  onContinue: () => void;
}) {
  const byKey = useMemo(() => {
    const m = new Map<FttxLayerKey, FttxDesignRunLayer>();
    layers.forEach(l => m.set(l.layer_key, l));
    return m;
  }, [layers]);

  const queryClient = useQueryClient();
  // Prefix match: reloads the run and its layer list.
  const refresh = () => queryClient.invalidateQueries({ queryKey: runKey(run.id) });

  const pendingLayerEdits = useIsMutating({ mutationKey: ['fttx-layer-edit', run.id] });
  const required = requiredLayerKeys(run.config);
  const allRequiredUploaded = required.every(k => byKey.has(k));
  const homepassLayer = byKey.get('homepass');
  const homepassField = homepassFieldState(run, homepassLayer);
  const [continueError, setContinueError] = useState<string | null>(null);

  // Readiness never navigates by itself. Save and Continue re-reads the run
  // and its layers from the server and advances only if that authoritative
  // state has every required upload and a valid saved count field.
  const continueMutation = useMutation({
    mutationFn: async () => {
      const [freshRun, freshLayers] = await Promise.all([
        queryClient.fetchQuery({ queryKey: runKey(run.id), queryFn: () => fttxDesignerApi.getRun(run.id), staleTime: 0 }),
        queryClient.fetchQuery({ queryKey: [...runKey(run.id), 'layers'], queryFn: () => fttxDesignerApi.listLayers(run.id), staleTime: 0 }),
      ]);
      const keys = new Set(freshLayers.map(l => l.layer_key));
      const missing = requiredLayerKeys(freshRun.config).filter(k => !keys.has(k));
      if (missing.length) throw new Error(`Upload ${missing.map(k => LAYER_LABELS[k]).join(', ')} first.`);
      const check = homepassFieldState(freshRun, freshLayers.find(l => l.layer_key === 'homepass'));
      if (!check.valid) throw new Error(check.problem ?? 'Choose the field holding the customer count.');
    },
    onMutate: () => setContinueError(null),
    onSuccess: () => onContinue(),
    onError: (e: Error) => setContinueError(e.message),
  });
  const canContinue = allRequiredUploaded && pendingLayerEdits === 0 && homepassField.valid && !continueMutation.isPending;

  const requiredCount = required.filter(key => byKey.has(key)).length;
  return (
    <div className={s.uploadSection}>
      <div className={s.uploadHeading}><h2>Input layers</h2><span aria-live="polite">{requiredCount} of {required.length} required uploaded</span></div>
      <div className={s.uploadList}>
        {layerKeysInOrder(run.config).map(key => (
          <div key={key} className={s.uploadItem}>
            <LayerUploadCard run={run} layerKey={key} uploaded={byKey.get(key)} onUploaded={refresh} />
            {key === 'homepass' && homepassLayer && <div className={s.homepassSelector}><HomepassFieldSelector run={run} homepassLayer={homepassLayer} /></div>}
          </div>
        ))}
      </div>
      {run.config?.deployment_type === 'underground' && <SurveyUploadCard run={run} uploaded={byKey.get('survey')} onUploaded={refresh} />}
      {continueError && <p className={s.uploadError} role="alert">{continueError}</p>}
      <div className={s.uploadFooter}><span>GeoJSON files (.geojson or .json)</span><Button variant="primary" onClick={() => continueMutation.mutate()} disabled={!canContinue}>
        {continueMutation.isPending ? <><Spinner size="xs" /> Checking…</> : 'Save and Continue'}
      </Button></div>
    </div>
  );
}

// ── Step 3: Review & Run ─────────────────────────────────────
function StepReview({
  run, layers, onQueued,
}: {
  run: FttxDesignRun;
  layers: FttxDesignRunLayer[];
  onQueued: () => void;
}) {
  const toast = useToast();

  const executeMutation = useMutation({
    mutationFn: () => fttxDesignerApi.executeRun(run.id),
    onSuccess: () => { toast.success('Design run started'); onQueued(); },
    onError: (e: ApiError) => toast.error('Could not start run', e?.detail),
  });

  const configRows: [string, unknown][] = [
    ['Project / Design Code', run.config.project_code || 'Not provided'],
    ['Region', run.config.region || 'Not provided'],
    ['State', run.config.state || 'Not provided'],
    ['Country', run.config.country || 'Not provided'],
    ['Deployment Type', run.config.deployment_type ?? 'aerial'],
    ['Cascade Architecture', run.config.cascade_architecture ?? 'pcc'],
    ['PON Architecture', run.config.pon_architecture ?? 'single_pon'],
    ['Box-to-box routing', run.config.b2b_routing_mode === 'pole_to_pole' ? 'Pole to pole' : 'Road network'],
    ['Documented cable exceptions', run.config.allow_documented_b2b_exceptions === true ? 'Enabled — requires engineering sign-off' : 'Disabled'],
    ['Coverage %', run.config.coverage_pct ?? 100],
    ['Homepass Field', run.config.homepass_field_name ?? 'Name (default)'],
    ['Optical Trace', run.config.optical_enabled === false ? 'Disabled' : 'Enabled'],
  ];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <div>
        <div style={{ fontSize: 12, fontWeight: 600, color: 'var(--chalk2)', marginBottom: 8 }}>Configuration</div>
        {run.config.allow_documented_b2b_exceptions === true && <div style={{ marginBottom: 8, padding: '10px 12px', border: '1px solid var(--status-warning-fg)', borderRadius: 8, color: 'var(--text-primary)', fontSize: 12 }}>
          Over-limit box-to-box cables will be included as documented engineering exceptions and need sign-off.
        </div>}
        <div style={{ background: 'var(--surface2)', borderRadius: 8, padding: '4px 16px' }}>
          {configRows.map(([label, value]) => (
            <div key={label} style={{ display: 'flex', justifyContent: 'space-between', padding: '8px 0', borderBottom: '1px solid var(--border)' }}>
              <span style={{ fontSize: 12, color: 'var(--chalk3)' }}>{label}</span>
              <span style={{ fontSize: 12, fontWeight: 600, color: 'var(--chalk1)' }}>{String(value)}</span>
            </div>
          ))}
        </div>
      </div>

      <div>
        <div style={{ fontSize: 12, fontWeight: 600, color: 'var(--chalk2)', marginBottom: 8 }}>Layers</div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
          {layers.map(l => (
            <span key={l.id} style={{
              padding: '4px 10px', borderRadius: 6, background: 'var(--surface2)',
              border: '1px solid var(--border)', fontSize: 12, color: 'var(--chalk2)',
            }}>
              {LAYER_LABELS[l.layer_key]}: {l.feature_count ?? 0}
            </span>
          ))}
        </div>
      </div>

      <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
        <Button onClick={() => executeMutation.mutate()} disabled={executeMutation.isPending}>
          {executeMutation.isPending ? <><Spinner size="xs" /> Starting…</> : '▶ Run Design'}
        </Button>
      </div>
    </div>
  );
}

// ── Step 4: Progress ──────────────────────────────────────────
function StepProgress({ runId }: { runId: string }) {
  const toast = useToast();
  const queryClient = useQueryClient();
  const [cancelRequested, setCancelRequested] = useState(false);
  const statusQuery = useQuery({
    queryKey: ['fttx-designer', 'run', runId, 'status'],
    queryFn:  () => fttxDesignerApi.getStatus(runId),
    refetchInterval: (query) => {
      const s = query.state.data?.status;
      return s && FTTX_TERMINAL_STATUSES.includes(s) ? false : 2000;
    },
  });
  const cancelMutation = useMutation({
    mutationFn: () => fttxDesignerApi.cancelRun(runId),
    onSuccess: run => {
      setCancelRequested(true);
      void queryClient.invalidateQueries({ queryKey: ['fttx-designer', 'run', runId] });
      void queryClient.invalidateQueries({ queryKey: ['fttx-designer', 'run', runId, 'status'] });
      toast.info(run.status === 'cancelled' ? 'Design cancelled' : 'Cancellation requested',
        run.status === 'cancelled' ? 'The queued design was stopped.' : 'The engine will stop at its next safe checkpoint.');
    },
    onError: (e: ApiError) => toast.error('Could not cancel design', e?.detail),
  });

  const s = statusQuery.data;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 16, padding: '20px 0' }}>
      <Spinner size="lg" />
      <div style={{ fontSize: 15, fontWeight: 600, color: 'var(--chalk1)' }}>
        {statusQuery.isError ? 'Progress unavailable; reconnecting to the design worker…' : s?.progress_message || 'Running network design…'}
      </div>
      <div style={{ width: '100%', maxWidth: 420, background: 'var(--surface2)', borderRadius: 999, height: 10, overflow: 'hidden' }}>
        <div style={{
          width: `${s?.progress_pct ?? 0}%`, height: '100%',
          background: 'var(--accent)', transition: 'width 0.3s ease',
        }} />
      </div>
      <div style={{ fontSize: 12, color: 'var(--chalk3)' }}>{s?.progress_pct ?? 0}%</div>
      <Button variant="secondary" leftIcon={<Square size={15} />} onClick={() => cancelMutation.mutate()}
        disabled={cancelMutation.isPending || cancelRequested || s?.status === 'cancelling' || s?.status === 'cancelled'}>
        {cancelMutation.isPending ? 'Requesting cancellation…' : cancelRequested || s?.status === 'cancelling' ? 'Cancellation in progress' : 'Cancel design'}
      </Button>
    </div>
  );
}

// ── Step 5: Results ───────────────────────────────────────────
function StepResults({ run, navigate }: { run: FttxDesignRun; navigate: (path: string) => void }) {
  const toast = useToast();
  const queryClient = useQueryClient();

  const rerunMutation = useMutation({
    mutationFn: (configOverrides: Record<string, unknown>) => fttxDesignerApi.rerunFailedRun(run.id, configOverrides),
    onSuccess: (rerun) => {
      queryClient.invalidateQueries({ queryKey: ['fttx-designer', 'runs'] });
      toast.success('Rerun started', rerun.config.allow_documented_b2b_exceptions === true
        ? 'Saved layers reused. Over-limit cables will be listed and costed for engineering sign-off.'
        : 'Your saved configuration and uploaded layers were reused.');
      navigate(`/fttx-designer/${rerun.id}`);
    },
    onError: (e: ApiError) => toast.error('Could not rerun design', e?.detail),
  });

  const resultsQuery = useQuery({
    queryKey: ['fttx-designer', 'run', run.id, 'results'],
    queryFn:  () => fttxDesignerApi.getResults(run.id),
    enabled:  run.status === 'completed',
  });

  const logMutation = useMutation({
    mutationFn: () => fttxDesignerApi.getLog(run.id),
    onSuccess: (data) => {
      if (!data.log_text) { toast.info('No log available'); return; }
      const blob = new Blob([data.log_text], { type: 'text/plain' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `fttx_run_${run.id.slice(0, 8)}.log`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      // Let the browser start consuming the Blob before releasing its URL.
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    },
    onError: (e: ApiError) => toast.error('Could not fetch log', e?.detail),
  });

  const dedReportMutation = useMutation({
    mutationFn: () => fttxDesignerApi.generateDedReport(run.id),
    onSuccess: (report) => {
      downloadDedReport(report);
      toast.success('DED report generated', `${report.filename} + ${report.warnings_filename}`);
    },
    onError: (e: ApiError) => toast.error('Could not generate DED report', e?.detail),
  });

  const summary = (run.result_summary ?? {}) as Record<string, any>;
  const optical = summary.optical as Record<string, any> | undefined;
  const hasB2bLengthFailure = run.error_message?.includes('[CABLE_LENGTH_EXCEEDED]') ?? false;

  if (run.status === 'failed') {
    return (
      <div className={s.outcome}>
        <div className={s.failureBanner}>
          <CircleAlert size={21} />
          <div><h2>Design run failed</h2><p>{run.error_message || 'An unexpected error occurred while processing this design.'}</p></div>
        </div>
        <div className={s.outcomeActions}>
          <Button variant="primary" leftIcon={<RotateCcw size={16} />} onClick={() => rerunMutation.mutate({})} loading={rerunMutation.isPending}>
            Rerun design
          </Button>
          {hasB2bLengthFailure && (
            <Button variant="secondary" leftIcon={<RotateCcw size={16} />} onClick={() => rerunMutation.mutate({ allow_documented_b2b_exceptions: true })} loading={rerunMutation.isPending}>
              Rerun with documented exceptions
            </Button>
          )}
          <Button variant="secondary" leftIcon={<FileDown size={16} />} onClick={() => logMutation.mutate()} disabled={logMutation.isPending}>
            {logMutation.isPending ? 'Fetching log…' : 'Download log'}
          </Button>
          <Button variant="ghost" leftIcon={<ArrowLeft size={16} />} onClick={() => navigate('/fttx-designer')}>Back to runs</Button>
        </div>
        {hasB2bLengthFailure && <p style={{ margin: '-6px 0 0', color: 'var(--chalk3)', fontSize: 12, textAlign: 'right' }}>
          This opt-in completes the design with over-limit cables flagged and costed for engineering sign-off.
        </p>}
      </div>
    );
  }

  if (run.status === 'cancelled') {
    return (
      <div className={s.cancelledState}>
        <div className={s.cancelledMark}><Network size={23} /></div>
        <h2>This run was cancelled</h2>
        <p>No design outputs were generated for this run.</p>
        <Button variant="secondary" leftIcon={<ArrowLeft size={16} />} onClick={() => navigate('/fttx-designer')}>Back to runs</Button>
      </div>
    );
  }

  const opticalPass = Number(optical?.passed_customers ?? 0);
  const opticalMarginal = Number(optical?.marginal_customers ?? 0);
  const opticalFail = Number(optical?.failed_customers ?? 0);
  const opticalInvalid = Number(optical?.invalid_customers ?? 0);
  const opticalTotal = opticalPass + opticalMarginal + opticalFail + opticalInvalid;
  const boqCount = resultsQuery.data?.boq_rows?.length;

  return (
    <div className={s.results}>
      <div className={s.successBanner} role="status">
        <span className={s.successIcon}><CircleCheck size={20} /></span>
        <span><strong>Design completed successfully</strong><small>Network outputs and quantities are ready to review.</small></span>
        <Badge className={s.successBadge} variant="resolved" dot>Completed</Badge>
      </div>

      <section className={s.inventory} aria-labelledby="inventory-title">
        <div className={s.sectionHeading}><div><h2 id="inventory-title">Network inventory</h2><p>Assets generated from this design</p></div></div>
        <dl className={s.metrics}>
        {[
          ['Homepasses', summary.homepass_count],
          ['FATs', summary.fat_count],
          ['FDTs', summary.fdt_count],
          ['Closures', summary.closure_count],
          ['Box-to-Box Cables', summary.b2b_cable_count],
          ['Drop Cables', summary.b2c_cable_count],
        ].map(([label, value]) => (
          <div key={label as string} className={s.metric}><dt>{label}</dt><dd>{value ?? '—'}</dd></div>
        ))}
        </dl>
      </section>

      {optical && (
        <section className={s.optical} aria-labelledby="optical-title">
          <div className={s.sectionHeading}><div><h2 id="optical-title">Optical power budget</h2><p>Customer link status against the configured power budget</p></div>
            <span className={s.opticalTotal}>{opticalTotal.toLocaleString()} evaluated</span>
          </div>
          <div className={s.budgetBar} aria-label={`${opticalPass} pass, ${opticalMarginal} marginal, ${opticalFail} fail${opticalInvalid ? `, ${opticalInvalid} invalid` : ''}`}>
            {opticalTotal > 0 && <>
              {opticalPass > 0 && <span className={s.budgetPass} style={{ width: `${opticalPass / opticalTotal * 100}%` }} />}
              {opticalMarginal > 0 && <span className={s.budgetMarginal} style={{ width: `${opticalMarginal / opticalTotal * 100}%` }} />}
              {opticalFail > 0 && <span className={s.budgetFail} style={{ width: `${opticalFail / opticalTotal * 100}%` }} />}
              {opticalInvalid > 0 && <span className={s.budgetInvalid} style={{ width: `${opticalInvalid / opticalTotal * 100}%` }} />}
            </>}
          </div>
          <div className={s.budgetLegend}>
            <Badge variant="resolved" dot>{opticalPass.toLocaleString()} pass</Badge>
            <Badge variant="warning" dot>{opticalMarginal.toLocaleString()} marginal</Badge>
            <Badge variant="critical" dot>{opticalFail.toLocaleString()} fail</Badge>
            {opticalInvalid > 0 && <Badge variant="default" dot>{opticalInvalid.toLocaleString()} invalid</Badge>}
          </div>
        </section>
      )}

      <div className={s.quantityNote}>
        <FileText size={16} />
        {resultsQuery.isLoading ? 'Loading bill of quantities…' : resultsQuery.isError ? 'Bill of quantities could not be loaded.' : `${boqCount ?? 0} bill of quantities line items generated.`}
      </div>

      <RunAssurancePanel
        run={run}
        opticalVerdict={(resultsQuery.data?.optical_loss_summary as Record<string, unknown> | null | undefined)?.validation as Record<string, unknown> | undefined}
        onError={(title, detail) => toast.error(title, detail)}
      />

      <div className={s.resultActions}>
        <div className={s.primaryAction}>
          <Button variant="primary" leftIcon={<MapPinned size={16} />} onClick={() => navigate(`/network?fttxRun=${encodeURIComponent(run.id)}`)}>
            View design on map
          </Button>
          <Button variant="secondary" leftIcon={<FileText size={16} />} onClick={() => dedReportMutation.mutate()} disabled={dedReportMutation.isPending}>
            {dedReportMutation.isPending ? <><Spinner size="xs" /> Generating report…</> : 'Generate DED report'}
          </Button>
        </div>
        <div className={s.secondaryActions}>
          <Button variant="ghost" leftIcon={<FileDown size={16} />} onClick={() => logMutation.mutate()} disabled={logMutation.isPending}>
            {logMutation.isPending ? 'Fetching log…' : 'Download log'}
          </Button>
          <Button variant="ghost" leftIcon={<ArrowLeft size={16} />} onClick={() => navigate('/fttx-designer')}>Back to runs</Button>
        </div>
      </div>
    </div>
  );
}

// ── Page shell ─────────────────────────────────────────────────
function FttxDesignerWizardContent() {
  const { runId } = useParams<{ runId: string }>();
  const navigate = useNavigate();
  const [stepSelection, setStepSelection] = useState<{ runId: string; step: StepId } | null>(null);

  const runQuery = useQuery({
    queryKey: ['fttx-designer', 'run', runId],
    queryFn:  () => fttxDesignerApi.getRun(runId!),
    enabled:  !!runId,
    refetchInterval: (query) => {
      const s = query.state.data?.status;
      return s === 'queued' || s === 'running' || s === 'cancelling' ? 4000 : false;
    },
  });

  const layersQuery = useQuery({
    queryKey: ['fttx-designer', 'run', runId, 'layers'],
    queryFn:  () => fttxDesignerApi.listLayers(runId!),
    enabled:  !!runId,
  });

  const queryClient = useQueryClient();
  const refreshRun = () => queryClient.invalidateQueries({ queryKey: ['fttx-designer', 'run', runId] });

  if (!runId) return <div className={s.statePage}>No run selected.</div>;
  if (runQuery.isLoading) return <div className={s.statePage}><Spinner size="md" /></div>;
  if (runQuery.isError || !runQuery.data) {
    return (
      <div className={s.statePage}>
        <div className={s.failureBanner}><CircleAlert size={20} /><div><h2>Design run not found</h2><p>It may have been removed or you may not have access to it.</p></div></div>
        <Button variant="secondary" leftIcon={<ArrowLeft size={16} />} onClick={() => navigate('/fttx-designer')}>Back to runs</Button>
      </div>
    );
  }

  const run = runQuery.data;
  const step = stepSelection?.runId === run.id ? stepSelection.step : stepForStatus(run);
  const canEditSetup = run.status === 'draft' || run.status === 'layers_pending' || run.status === 'ready';

  return (
    <main className={`${s.page} liquid-glass-backdrop`}>
      <div className={s.inner}>
        <header className={s.header}>
          <Button variant="ghost" size="sm" className={s.backButton} aria-label="Back to design runs" onClick={() => navigate('/fttx-designer')}><ArrowLeft size={20} /></Button>
          <div className={s.headerTitle}>
            <h1>{String(run.config.project_name || run.name || `Design Run ${run.id.slice(0, 8)}`)}</h1>
            {/* C.5: the project and design this run belongs to */}
            <p role="note" style={{ margin: '4px 0 0', fontSize: 12 }}>
              {run.project_id
                ? <>Part of <Link to={`/projects/${run.project_id}?tab=design`}>{run.project_name} › {run.design_name}</Link></>
                : <>Not in a project yet. <Link to="/fttx-designer?show=unlinked">Attach it from Design runs</Link> once it has completed.</>}
            </p>
          </div>
        </header>
        <StepIndicator current={step} canEditSetup={canEditSetup} onSelect={selected => setStepSelection({ runId: run.id, step: selected })} />
        <section className={`${s.stepPanel} ${step <= 3 ? s.setupPanel : ''}`} aria-label={`${step === 5 ? 'Results' : step === 4 ? 'Design progress' : 'Design setup'} step`}>
          {step >= 4 && <div className={s.panelHead}>
            <div className={s.panelIcon}><Network size={18} /></div>
            <div><h2>{run.status === 'failed' ? 'Design run failed' : run.status === 'cancelled' ? 'Design run cancelled' : run.status === 'cancelling' ? 'Stopping design run' : step === 5 ? 'Design results' : step === 4 ? 'Design in progress' : 'Design setup'}</h2>
              <p>{run.status === 'failed' ? 'Review the error and download the run log for troubleshooting.' : run.status === 'cancelled' ? 'This run was stopped before outputs were generated.' : run.status === 'cancelling' ? 'Cancellation was requested. The worker is stopping at its next safe checkpoint.' : step === 5 ? 'Review generated network assets and deliverables.' : step === 4 ? 'The designer is processing your network layers.' : 'Configure the run and prepare the source layers.'}</p>
            </div>
          </div>}
          {step === 1 && <StepConfig run={run} onSaved={() => { setStepSelection({ runId: run.id, step: 2 }); refreshRun(); }} />}
          {step === 2 && <StepLayers run={run} layers={layersQuery.data ?? []} onContinue={() => setStepSelection({ runId: run.id, step: 3 })} />}
          {step === 3 && <StepReview run={run} layers={layersQuery.data ?? []} onQueued={() => { setStepSelection(null); refreshRun(); }} />}
          {step === 4 && <StepProgress runId={run.id} />}
          {step === 5 && <StepResults run={run} navigate={navigate} />}
        </section>
      </div>
    </main>
  );
}

export default function FttxDesignerWizardPage() {
  return (
    <ErrorBoundary>
      <FttxDesignerWizardContent />
    </ErrorBoundary>
  );
}
