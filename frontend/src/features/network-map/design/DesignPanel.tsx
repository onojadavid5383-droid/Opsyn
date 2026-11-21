// ============================================================
// OPSYN DESIGN — the left panel in design mode (replaces the layer
// panel). The design's name, project, version and status are in the top
// bar and toolbar (DesignTitle.tsx); the panel opens on the way back to
// the project, the map mode switch and the hide button. Then the boundary (draw,
// from inputs, clear) and the design's inputs: one row per layer with its
// count, a map switch, its attribute table, upload (replace or add) and
// remove. Then the design's own layers (FDTs, FATs, drops…), as the FTTx
// run preview lists them: a map switch, draw order, a label field and the
// attribute table (a row click finds the feature on the map). The live
// network stays on the map underneath as dimmed context.
// ============================================================

import { useId, useMemo, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ArrowDown, ArrowLeft, ArrowUp, Focus, PanelLeftClose, PenLine, Shapes, Table2, Trash2, Upload, X } from 'lucide-react';
import type { Design, DesignInputLayer, DesignInputUploadResult } from '@shared';
import {
  INPUT_LAYERS, INPUT_META, designError, isEditable, type InputLayerMeta,
} from './designFormat';
import {
  useBoundaryFromInputs, useDesignFeatures, useDesignInputs, useRemoveInputs, useUpdateDesign, useUploadInputs,
} from './designQueries';
import { useDesignMapStore } from './designStore';
import { OUTPUT_GROUPS, countGroups, outputGroup, sampleLabelFields, type OutputGroup } from './designOutputs';
import { markerDataUrl } from '../markerImages';
import { toolColor } from '../toolColors';
import { DUCT_COLOR } from '../NetworkLayers';
import s from '../NetworkMap.module.css';
import d from './Design.module.css';

function InputSwatch({ meta }: { meta: InputLayerMeta }) {
  return (
    <svg className={s.swatch} viewBox="0 0 26 26" aria-hidden="true">
      {meta.geometry === 'line' && (<>
        <path d="M3 19 C 9 19, 12 7, 23 7" fill="none" stroke="#FFFFFF" strokeWidth={6} strokeLinecap="round" />
        <path d="M3 19 C 9 19, 12 7, 23 7" fill="none" stroke={meta.color} strokeWidth={3} strokeLinecap="round" />
      </>)}
      {meta.geometry === 'area' && <rect x="5" y="6" width="16" height="14" rx="1.5" fill={meta.color} fillOpacity={0.3} stroke={meta.color} strokeWidth={1.5} />}
      {meta.geometry === 'point' && (meta.key === 'homepass'
        ? <circle cx="13" cy="13" r="6" fill="#FFFFFF" stroke={meta.color} strokeWidth={2.5} />
        : <circle cx="13" cy="13" r={meta.key === 'pickup' ? 7 : 5} fill={meta.color} stroke="#FFFFFF" strokeWidth={2} />)}
    </svg>
  );
}

function UploadOutcome({ result, error }: { result: DesignInputUploadResult | undefined; error: unknown }) {
  if (error) return <p className={d.err} role="alert">{designError(error, 'The file could not be uploaded.')}</p>;
  if (!result) return null;
  if (result.status === 'rejected') {
    return (
      <div className={d.outcome} data-tone="bad" role="alert">
        <p>Nothing was saved: {result.errors.length} {result.errors.length === 1 ? 'problem' : 'problems'} in the file.</p>
        <ul>
          {result.errors.slice(0, 5).map((e, i) => (
            <li key={i}>{e.row ? `Feature ${e.row}: ` : ''}{e.error}</li>
          ))}
          {result.errors.length > 5 && <li>…and {result.errors.length - 5} more</li>}
        </ul>
      </div>
    );
  }
  return (
    <div className={d.outcome} data-tone="ok" role="status">
      <p>Saved {result.feature_count.toLocaleString('en-GB')} features.</p>
      {result.warnings.length > 0 && <ul>{result.warnings.map(w => <li key={w}>{w}</li>)}</ul>}
    </div>
  );
}

function InputRow({ designId, layer, editable, importing = false }: { designId: string; layer: DesignInputLayer; editable: boolean; importing?: boolean }) {
  const meta = INPUT_META[layer.layer_key];
  const key = meta.key;
  const count = layer.feature_count;
  const LayerName = importing ? 'div' : 'label';
  const id = useId();
  const fileRef = useRef<HTMLInputElement>(null);
  const [pending, setPending] = useState<File | null>(null);
  const [confirmRemove, setConfirmRemove] = useState(false);
  const { hiddenInputs, toggleInput, table, toggleTable } = useDesignMapStore();
  const tableOpen = table?.source === 'input' && table.key === key;
  const upload = useUploadInputs(designId);
  const remove = useRemoveInputs(designId);

  const send = (file: File, mode: 'replace' | 'append') => {
    setPending(null);
    upload.mutate({ layer: key, file, mode });
  };
  const onFile = (file: File | undefined) => {
    if (!file) return;
    if (fileRef.current) fileRef.current.value = '';
    upload.reset();
    if (count === 0) send(file, 'replace');
    else setPending(file);                        // ask: replace or add?
  };

  return (
    <li className={d.inputItem}>
      <div className={`${s.row} ${d.inputRow}`} data-empty={count === 0}>
        <InputSwatch meta={meta} />
        <LayerName className={s.rowLabel} htmlFor={importing ? undefined : id}>
          {meta.label}
          {!importing && layer.last_upload?.filename && <span className={s.rowHint}>{layer.last_upload.filename}</span>}
        </LayerName>
        <span className={s.rowCount} aria-label={`${count} features`}>{count.toLocaleString('en-GB')}</span>
        {!importing && <input id={id} type="checkbox" checked={!hiddenInputs.includes(key)} onChange={() => toggleInput(key)}
          aria-label={`Show ${meta.label.toLowerCase()} on the map`} />}

        <div className={d.inputTools}>
          {!importing && (
            <button type="button" className={d.miniBtn} aria-pressed={tableOpen} onClick={() => toggleTable({ source: 'input', key })}
              aria-label={`Open ${meta.label.toLowerCase()} attribute table`} title="Attribute table">
              <Table2 size={14} aria-hidden />
            </button>
          )}
          {importing && (
            <>
              <input
                ref={fileRef}
                type="file"
                accept=".geojson,.json,.xlsx"
                className={s.srOnly}
                tabIndex={-1}
                aria-hidden="true"
                onChange={e => onFile(e.target.files?.[0])}
              />
              <button type="button" className={d.miniBtn} onClick={() => fileRef.current?.click()} disabled={upload.isPending}
                aria-label={`Upload ${meta.label.toLowerCase()}`} aria-busy={upload.isPending}
                title={`Upload ${meta.label.toLowerCase()}: ${meta.accepts}`}>
                <Upload size={15} aria-hidden />
              </button>
            </>
          )}
          {!importing && editable && !confirmRemove && (
            <button type="button" className={d.miniBtn} onClick={() => setConfirmRemove(true)} aria-label={`Remove ${meta.label.toLowerCase()}`}>
              <Trash2 size={14} aria-hidden />
            </button>
          )}
        </div>

      </div>

      {pending && (
        <div className={d.choice} role="group" aria-label={`What to do with ${pending.name}`}>
          <p><strong>{pending.name}</strong>: replace the {count.toLocaleString('en-GB')} {meta.label.toLowerCase()} or add to them?</p>
          <div className={d.choiceBtns}>
            <button type="button" className={d.miniBtn} data-strong onClick={() => send(pending, 'replace')}>Replace</button>
            <button type="button" className={d.miniBtn} onClick={() => send(pending, 'append')}>Add to them</button>
            <button type="button" className={d.miniBtn} onClick={() => setPending(null)}>Cancel</button>
          </div>
        </div>
      )}

      {confirmRemove && (
        <div className={d.choice} role="group" aria-label={`Remove ${meta.label.toLowerCase()}`}>
          <p>Remove all {count.toLocaleString('en-GB')} {meta.label.toLowerCase()} from this design?</p>
          <div className={d.choiceBtns}>
            <button type="button" className={d.miniBtn} data-danger
              onClick={() => remove.mutate(key, { onSettled: () => setConfirmRemove(false) })} disabled={remove.isPending}>
              {remove.isPending ? 'Removing…' : 'Remove'}
            </button>
            <button type="button" className={d.miniBtn} onClick={() => setConfirmRemove(false)}>Keep</button>
          </div>
        </div>
      )}
      {remove.isError && <p className={d.err} role="alert">{designError(remove.error)}</p>}
      <UploadOutcome result={upload.data} error={upload.error} />
    </li>
  );
}

function useInputLayers(design: Design) {
  const query = useDesignInputs(design.id);
  const byKey = new Map(query.data?.map(layer => [layer.layer_key, layer]));
  return {
    query,
    layers: INPUT_LAYERS.map(meta => byKey.get(meta.key) ?? {
      layer_key: meta.key, label: meta.label, feature_count: design.input_counts[meta.key] ?? 0, last_upload: null,
    }),
  };
}

export function DesignImportDialog({ design, onClose }: { design: Design; onClose: () => void }) {
  const { layers, query } = useInputLayers(design);

  return (
    <>
      <header className={d.importHeader}>
        <div><h2>Import layers</h2><p>GeoJSON or Excel</p></div>
        <button type="button" className={d.closeBtn} onClick={onClose} aria-label="Close import"><X size={18} aria-hidden /></button>
      </header>
      <div className={d.importBody}>
        {query.isError && <p className={d.err} role="alert">{designError(query.error, "Couldn't load the inputs.")}</p>}
        <ul className={d.inputList}>
          {layers.map(layer => <InputRow key={layer.layer_key} designId={design.id} layer={layer} editable importing />)}
        </ul>
      </div>
    </>
  );
}

// ── The design's own layers (as the FTTx run preview lists them) ──

function OutputSwatch({ group }: { group: OutputGroup }) {
  if (group.kind === 'asset') return <img className={s.swatch} src={markerDataUrl(group.icon ?? 'CABINET')} alt="" width={24} height={24} />;
  const color = group.kind === 'duct' ? DUCT_COLOR : toolColor(group.types[0] ?? 'INTERNAL');
  return (
    <svg className={s.swatch} viewBox="0 0 26 26" aria-hidden="true">
      <path d="M3 19 C 9 19, 12 7, 23 7" fill="none" stroke="#FFFFFF" strokeWidth={6} strokeLinecap="round" />
      <path d="M3 19 C 9 19, 12 7, 23 7" fill="none" stroke={color} strokeWidth={3} strokeLinecap="round"
        strokeDasharray={group.kind === 'duct' ? '4 3' : undefined} />
    </svg>
  );
}

function OutputLayers({ design }: { design: Design }) {
  const ws = useDesignFeatures(design.id);
  const {
    hiddenOutputs, toggleOutput, outputOrder, moveOutput, outputLabels, setOutputLabel, table, toggleTable,
  } = useDesignMapStore();
  const counts = useMemo(() => countGroups(ws.data), [ws.data]);
  const present = outputOrder.filter(k => (counts[k] ?? 0) > 0);
  const fields = useMemo(
    () => Object.fromEntries(OUTPUT_GROUPS.map(g => [g.key, sampleLabelFields(ws.data, g.key)])),
    [ws.data],
  );
  const total = Object.values(counts).reduce((a, b) => a + b, 0);

  return (
    <section className={d.block} aria-labelledby="dp-outputs">
      <div className={d.blockHead}>
        <h2 id="dp-outputs">Design layers <span className={d.inputTotal}>{total.toLocaleString('en-GB')}</span></h2>
      </div>
      {ws.isError && <p className={d.err} role="alert">{designError(ws.error, "Couldn't load the design's layers.")}</p>}
      {ws.isLoading && <p className={d.blockNote}>Loading the design…</p>}
      {ws.data && !present.length && (
        <p className={d.blockNote}>Nothing designed yet: run Auto design, or draw with the Manual design tools.</p>
      )}
      <ul className={d.inputList}>
        {present.map((key, i) => {
          const g = outputGroup(key)!;
          const name = g.label.toLowerCase();
          const id = `dp-out-${key}`;
          const tableOpen = table?.source === 'output' && table.key === key;
          return (
            <li key={key} className={d.inputItem}>
              <div className={`${s.row} ${d.inputRow}`}>
                <OutputSwatch group={g} />
                <label className={s.rowLabel} htmlFor={id}>{g.label}</label>
                <span className={s.rowCount} aria-label={`${counts[key]} features`}>{counts[key].toLocaleString('en-GB')}</span>
                <input id={id} type="checkbox" checked={!hiddenOutputs.includes(key)} onChange={() => toggleOutput(key)}
                  aria-label={`Show ${name} on the map`} />
                <div className={d.inputTools}>
                  <button type="button" className={d.miniBtn} disabled={i === 0} onClick={() => moveOutput(key, -1, present)}
                    aria-label={`Draw ${name} above`} title="Draw above the layer before it">
                    <ArrowUp size={14} aria-hidden />
                  </button>
                  <button type="button" className={d.miniBtn} disabled={i === present.length - 1} onClick={() => moveOutput(key, 1, present)}
                    aria-label={`Draw ${name} below`} title="Draw below the layer after it">
                    <ArrowDown size={14} aria-hidden />
                  </button>
                  <button type="button" className={d.miniBtn} aria-pressed={tableOpen} onClick={() => toggleTable({ source: 'output', key })}
                    aria-label={`Open ${name} attribute table`} title="Attribute table">
                    <Table2 size={14} aria-hidden />
                  </button>
                </div>
              </div>
              <label className={d.labelField}>
                Label
                <select value={outputLabels[key] ?? ''} onChange={e => setOutputLabel(key, e.target.value)} aria-label={`${g.label} label field`}>
                  <option value="">No labels</option>
                  {fields[key]?.map(f => <option key={f} value={f}>{f}</option>)}
                </select>
              </label>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

interface Props {
  design: Design;
  onHide: () => void;
  onFit:  () => void;
}

export function DesignPanel({ design, onHide, onFit }: Props) {
  const navigate = useNavigate();
  const { query: inputs, layers } = useInputLayers(design);
  const fromInputs = useBoundaryFromInputs(design.id);
  const update = useUpdateDesign(design.id);
  const { drawing, setDrawing, mode, setMode } = useDesignMapStore();
  // Deployment follows approval (Phase 9 → 10)
  const deployable = design.status === 'APPROVED' || design.status === 'DEPLOYED';
  const editable = isEditable(design.status);
  const imported = layers.filter(layer => layer.feature_count > 0);
  const totalInputs = imported.reduce((sum, layer) => sum + layer.feature_count, 0);

  return (
    <aside className={`${s.panel} ${d.designPanel}`} aria-label="Design">
      <div className={d.panelTop}>
        <div className={d.panelNavigation}>
          <Link className={d.panelBack} to={`/projects/${design.project_id}`}
            aria-label={`Back to ${design.project_name ?? 'the project'}`} title={`Back to ${design.project_name ?? 'the project'}`}>
            <ArrowLeft size={15} aria-hidden />
            <span>Project</span>
          </Link>
          <button type="button" className={s.iconBtn} onClick={onHide} aria-label="Hide design panel" title="Hide design panel">
            <PanelLeftClose size={17} aria-hidden />
          </button>
        </div>
        <div className={`${s.modes} ${d.panelModes}`} role="group" aria-label="Map mode">
          <button type="button" className={s.mode} aria-pressed="false" onClick={() => navigate('/network')}>Network</button>
          <button type="button" className={s.mode} aria-pressed={mode === 'design'} onClick={() => setMode('design')}>Design</button>
          <button type="button" className={s.mode} aria-pressed={mode === 'deployment'} disabled={!deployable}
            title={deployable ? 'Open deployment' : 'Requires design and BOQ approval'} onClick={() => setMode('deployment')}>Deployment</button>
        </div>
      </div>

      <div className={`${s.groups} ${d.panelGroups}`}>
        <section className={`${d.block} ${d.boundaryBlock}`} aria-labelledby="dp-boundary">
          <div className={d.blockHead}>
            <h2 id="dp-boundary">Boundary</h2>
            <span className={d.blockState} data-set={!!design.boundary}>{design.boundary ? 'Set' : 'Not set'}</span>
          </div>

          {editable && (
            <div className={d.blockBtns}>
              <button type="button" className={d.miniBtn} data-strong={!design.boundary || undefined}
                aria-pressed={drawing} onClick={() => setDrawing(!drawing)}>
                <PenLine size={13} aria-hidden />{drawing ? 'Drawing…' : design.boundary ? 'Redraw' : 'Draw'}
              </button>
              <button type="button" className={d.miniBtn} onClick={() => fromInputs.mutate()}
                disabled={!totalInputs || fromInputs.isPending}
                title={totalInputs ? 'Outline every input, 30 m wide of the outermost' : 'Upload inputs first'}>
                <Shapes size={13} aria-hidden />{fromInputs.isPending ? 'Working…' : 'From inputs'}
              </button>
              {design.boundary && (
                <button type="button" className={d.miniBtn} onClick={() => update.mutate({ boundary: null })} disabled={update.isPending}>
                  Clear
                </button>
              )}
            </div>
          )}
          {(fromInputs.isError || update.isError) && (
            <p className={d.err} role="alert">{designError(fromInputs.error ?? update.error)}</p>
          )}
        </section>

        <section className={d.block} aria-labelledby="dp-inputs">
          <div className={d.blockHead}>
            <h2 id="dp-inputs">Input layers <span className={d.inputTotal}>{totalInputs.toLocaleString('en-GB')}</span></h2>
            {design.bbox && (
              <button type="button" className={d.fitDesign} onClick={onFit} title="Fit design on map">
                <Focus size={14} aria-hidden />Zoom to design
              </button>
            )}
          </div>

          {inputs.isError && <p className={d.err} role="alert">{designError(inputs.error, "Couldn't load the inputs.")}</p>}
          {imported.length > 0 ? <ul className={d.inputList}>
            {imported.map(layer => (
              <InputRow
                key={layer.layer_key}
                designId={design.id}
                layer={layer}
                editable={editable}
              />
            ))}
          </ul> : !inputs.isError && <p className={d.blockNote}>{inputs.isLoading ? 'Loading input layers…' : 'No input layers imported.'}</p>}
          {!editable && (
            <span className={d.readOnly}>Read only</span>
          )}
        </section>

        <OutputLayers design={design} />
      </div>
    </aside>
  );
}
