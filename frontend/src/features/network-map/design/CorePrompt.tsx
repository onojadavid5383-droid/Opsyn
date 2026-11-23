// ============================================================
// OPSYN DESIGN — "How many cores?" for a trunk cable (feeder, pickup,
// closure to FDT, distribution, internal), asked as its type is picked and
// before it is drawn. The server then shares the cores out as the auto
// run does (core_plan.py): a closure → FDT cable takes the closure's next
// block of 2 (4 Dual-PON) in 12-core buffer tubes; a feeder carries its
// closure's FDTs' cores. Box-to-box and drop cables are not asked: they
// keep the toolbar's core count.
// ============================================================

import { useEffect, useRef, useState } from 'react';
import { Check, X } from 'lucide-react';
import d from './Design.module.css';

const COUNTS = [12, 24, 48, 96, 144];
const LABEL: Record<string, string> = {
  FEEDER: 'Feeder', PICKUP: 'Pickup', CLOSURE_FDT: 'Closure to FDT', DISTRIBUTION: 'Distribution', INTERNAL: 'Internal',
};
/** The auto run's feeds are 24 or 48 cores; 24 is where a closure starts */
const DEFAULT: Record<string, number> = { FEEDER: 24, CLOSURE_FDT: 24 };

export function CorePrompt({ category, onChoose, onCancel }: {
  category: string; onChoose: (cores: number) => void; onCancel: () => void;
}) {
  const [cores, setCores] = useState(DEFAULT[category] ?? 12);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => { ref.current?.querySelector<HTMLButtonElement>('[aria-checked="true"]')?.focus(); }, []);
  const how = category === 'CLOSURE_FDT'
    ? 'Each FDT on this closure takes the next 2 cores (4 for Dual-PON), in 12-core buffer tubes, as in the auto run.'
    : category === 'FEEDER'
      ? 'A feeder into a closure carries its FDTs’ active and redundant cores, as in the auto run.'
      : 'Recorded as its cable type.';
  return (
    <div ref={ref} className={d.corePrompt} role="dialog" aria-label={`${LABEL[category] ?? category} cable cores`}
      onKeyDown={e => { if (e.key === 'Escape') { e.preventDefault(); onCancel(); } }}>
      <p className={d.corePromptTitle}><strong>{LABEL[category] ?? category} cable</strong> How many cores?</p>
      <div className={d.corePromptChoices} role="radiogroup" aria-label="Cores">
        {COUNTS.map(n => (
          <button key={n} type="button" role="radio" aria-checked={cores === n} className={d.corePromptChip}
            onClick={() => setCores(n)} onDoubleClick={() => onChoose(n)}>{n}</button>
        ))}
      </div>
      <p className={d.corePromptHint}>{how}</p>
      <div className={d.corePromptActions}>
        <button type="button" className={d.miniBtn} onClick={onCancel}><X size={14} aria-hidden />Cancel</button>
        <button type="button" className={d.miniBtn} data-strong onClick={() => onChoose(cores)}>
          <Check size={14} aria-hidden />Draw with {cores} cores
        </button>
      </div>
    </div>
  );
}
