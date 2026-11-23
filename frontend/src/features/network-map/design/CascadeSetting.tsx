// ============================================================
// OPSYN DESIGN — the design's cascading rule in the manual tools: how FDTs
// feed FATs (engine_config.cascade_architecture, chosen when the design is
// created). Sequential: wings of FATs in a chain, a 1:8 ends the wing.
// One to many: the FDT feeds every FAT directly. Changing it re-derives the
// wings on the server and the checks report what no longer fits.
// ============================================================

import { useQueryClient } from '@tanstack/react-query';
import { designKeys, useDesign, useUpdateDesign } from './designQueries';
import { designError, isEditable } from './designFormat';
import d from './Design.module.css';

const HINT = {
  pcc: 'Sequential: an FDT output starts a wing, 1:9 → 1:9 → 1:9 → 1:8. A 1:8 ends the wing.',
  legacy: 'One to many: draw a cable from the FDT to each FAT. FATs don’t feed other FATs.',
} as const;

export function CascadeSetting({ designId }: { designId: string }) {
  const design = useDesign(designId);
  const update = useUpdateDesign(designId);
  const qc = useQueryClient();
  if (!design.data) return null;
  const config = design.data.engine_config ?? {};
  const value = config.cascade_architecture === 'legacy' ? 'legacy' : 'pcc';
  return (
    <div className={d.toolHint}>
      <label className={d.coreSelector}>Cascading
        <select aria-label="Cascading" value={value} disabled={!isEditable(design.data.status) || update.isPending}
          onChange={e => update.mutate({ engine_config: { ...config, cascade_architecture: e.target.value } },
            { onSuccess: () => { qc.invalidateQueries({ queryKey: designKeys.validation(designId) }); qc.invalidateQueries({ queryKey: designKeys.features(designId) }); } })}>
          <option value="pcc">Sequential</option>
          <option value="legacy">One to many</option>
        </select>
      </label>
      <p className={d.toolHint}>{HINT[value]}</p>
      {update.isError && <p className={d.err} role="alert">{designError(update.error, 'The cascading rule could not be changed.')}</p>}
    </div>
  );
}
