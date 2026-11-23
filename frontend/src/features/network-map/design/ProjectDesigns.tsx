// ============================================================
// OPSYN DESIGN — a project's network designs (project page, "Network
// designs" tab). Lists the designs, creates one (V1, Draft), and opens
// each in the map's design mode: /network?mode=design&design=<id>.
// ============================================================

import { useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { formatDistanceToNow } from 'date-fns';
import { Map as MapIcon, Network, PencilRuler, Plus, Sparkles, Workflow } from 'lucide-react';
import type { Design, DesignMethod } from '@shared';
import { Badge } from '../../../components/ui';
import { useCreateDesign, useProjectDesigns } from './designQueries';
import { DESIGN_STATUS_LABEL, DESIGN_STATUS_TONE, designError, designHref, isEditable } from './designFormat';
import d from './Design.module.css';

// The method that made a design, as a plain label (not a control): Hybrid = auto design refined by hand
const METHOD_LABEL = { auto: 'Hybrid', manual: 'Manual' } as const;
// How FATs are fed (engine_config.cascade_architecture): the auto design's engine and the manual rules read the same value
type Cascade = 'pcc' | 'legacy';
const CASCADE_LABEL: Record<Cascade, string> = { pcc: 'Sequential', legacy: 'One to many' };
const cascadeOf = (design: Design): Cascade => design.engine_config?.cascade_architecture === 'legacy' ? 'legacy' : 'pcc';

const panelHref = (id: string, panel: 'auto' | 'manual' | 'boq') => `${designHref(id)}&panel=${panel}`;
const openHref = (design: Design) => isEditable(design.status)
  ? panelHref(design.id, design.method === 'auto' ? 'auto' : 'manual')
  : designHref(design.id);

function inputsLine(design: Design): string {
  const c = design.input_counts;
  const parts = [
    c.road && `${c.road.toLocaleString('en-GB')} road segments`,
    c.homepass && `${c.homepass.toLocaleString('en-GB')} homepasses`,
    c.pole && `${c.pole.toLocaleString('en-GB')} poles`,
  ].filter(Boolean);
  return parts.length ? parts.join(' · ') : 'No inputs uploaded yet';
}

function ago(iso: string): string {
  try { return formatDistanceToNow(new Date(iso), { addSuffix: true }); } catch { return iso; }
}

export function ProjectDesigns({ projectId }: { projectId: string }) {
  const designs = useProjectDesigns(projectId);
  const create = useCreateDesign(projectId);
  const [adding, setAdding] = useState(false);
  const [name, setName] = useState('');
  const [method, setMethod] = useState<DesignMethod | null>(null);
  const [cascade, setCascade] = useState<Cascade | null>(null);

  const closeForm = () => { setAdding(false); setName(''); setMethod(null); setCascade(null); create.reset(); };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!name.trim() || !method || !cascade || create.isPending) return;
    create.mutate({ name: name.trim(), method, engine_config: { cascade_architecture: cascade } }, { onSuccess: closeForm });
  };

  return (
    <section className={d.designs} aria-labelledby="pd-title">
      <header className={d.designsHead}>
        <div>
          <h2 id="pd-title" className={d.designsTitle}>Network designs</h2>
          <p className={d.designsLede}>
            Each design has its own boundary and inputs. Open one on the map to upload roads and
            homepasses, check it, and read its bill of quantities.
          </p>
        </div>
        <div className={d.designsActions}>
          <Link className={d.ghostBtn} to="/network"><MapIcon size={15} aria-hidden />Open network map</Link>
          {!adding && (
            <button type="button" className={d.solidBtn} onClick={() => setAdding(true)}>
              <Plus size={15} aria-hidden />New design
            </button>
          )}
        </div>
      </header>

      {adding && (
        <form className={d.newDesign} onSubmit={submit}>
          <label htmlFor="pd-name">Design name</label>
          <div className={d.newDesignRow}>
            <input
              id="pd-name"
              value={name}
              onChange={e => setName(e.target.value)}
              placeholder="e.g. Allen Avenue phase 1"
              maxLength={200}
              autoFocus
            />
          </div>
          <fieldset className={d.designMethods} disabled={create.isPending}>
            <legend>Design method</legend>
            <label>
              <input type="radio" name="design-method" checked={method === 'manual'} onChange={() => setMethod('manual')} />
              <PencilRuler size={16} aria-hidden />
              <span><strong>Manual</strong><small>Place equipment and route cables on the map.</small></span>
            </label>
            <label>
              <input type="radio" name="design-method" checked={method === 'auto'} onChange={() => setMethod('auto')} />
              <Sparkles size={16} aria-hidden />
              <span><strong>Hybrid</strong><small>Generate a design from inputs and refine it by hand.</small></span>
            </label>
          </fieldset>
          <fieldset className={d.designMethods} disabled={create.isPending}>
            <legend>Cascading — how FDTs feed FATs</legend>
            <label>
              <input type="radio" name="design-cascade" checked={cascade === 'pcc'} onChange={() => setCascade('pcc')} />
              <Workflow size={16} aria-hidden />
              <span><strong>Sequential</strong><small>Each FDT output starts a wing of FATs in a chain: 1:9 → 1:9 → 1:9 → 1:8. A 1:2 has wings A–B, a 1:2 dual or 1:4 A–D, a 1:4 dual A–H. A 1:8 ends the wing.</small></span>
            </label>
            <label>
              <input type="radio" name="design-cascade" checked={cascade === 'legacy'} onChange={() => setCascade('legacy')} />
              <Network size={16} aria-hidden />
              <span><strong>One to many</strong><small>The FDT connects directly to every FAT it feeds. FATs don't feed other FATs.</small></span>
            </label>
          </fieldset>
          <div className={d.newDesignRow}>
            <button type="submit" className={d.solidBtn} disabled={!name.trim() || !method || !cascade || create.isPending}>
              {create.isPending ? 'Creating…' : 'Create design'}
            </button>
            <button type="button" className={d.ghostBtn} onClick={closeForm} disabled={create.isPending}>Cancel</button>
          </div>
          {create.isError && <p className={d.err} role="alert">{designError(create.error, 'The design could not be created.')}</p>}
        </form>
      )}

      {designs.isLoading && <div className={d.skel} aria-label="Loading designs" />}
      {designs.isError && <p className={d.err} role="alert">{designError(designs.error, "Couldn't load this project's designs.")}</p>}

      {designs.data && designs.data.length === 0 && !adding && (
        <div className={d.emptyCard}>
          <p className={d.emptyTitle}>No designs yet</p>
          <p>Start one, then upload the area's roads and homepasses on the map.</p>
          <button type="button" className={d.solidBtn} onClick={() => setAdding(true)}>
            <Plus size={15} aria-hidden />New design
          </button>
        </div>
      )}

      {designs.data && designs.data.length > 0 && (
        <ul className={d.designList}>
          {designs.data.map(design => (
            <li key={design.id} className={d.designItem}>
              <div className={d.designMain}>
                <p className={d.designName}>
                  <Link to={openHref(design)}>{design.name}</Link>
                </p>
                <p className={d.designMeta}>
                  {design.current_version ? `Version ${design.current_version.version_no}` : 'No version'}
                  {' · '}updated {ago(design.updated_at)}
                </p>
                <p className={d.designMeta}>{inputsLine(design)}</p>
              </div>
              {design.method && (
                <span aria-label={`Design method: ${METHOD_LABEL[design.method]}`}>
                  <Badge tone="neutral">{METHOD_LABEL[design.method]}</Badge>
                </span>
              )}
              <span aria-label={`Cascading: ${CASCADE_LABEL[cascadeOf(design)]}`}>
                <Badge tone="neutral">{CASCADE_LABEL[cascadeOf(design)]}</Badge>
              </span>
              <Badge tone={DESIGN_STATUS_TONE[design.status]} dot>{DESIGN_STATUS_LABEL[design.status]}</Badge>
              <Link className={d.ghostBtn} to={openHref(design)} aria-label={`Open design: ${design.name}`}>
                Open design
              </Link>
              <Link className={d.ghostBtn} to={panelHref(design.id, 'boq')} aria-label={`BOQ: ${design.name}`}>
                BOQ
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
