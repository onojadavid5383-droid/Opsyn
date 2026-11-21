// C.2 (classification addendum): a task's stored scope, shown as text (not colour alone) on cards and list rows.
// Internal = work inside the creator's department; External = a request to another department or from an outside app.
import type { Task } from '@shared';

export default function ScopeBadge({ scope }: { scope: Task['task_scope'] }) {
  const external = scope === 'external';
  return (
    <span
      data-scope={external ? 'external' : 'internal'}
      style={{
        fontSize: 9, fontWeight: 600, padding: '1px 5px', borderRadius: 3, letterSpacing: '0.03em', whiteSpace: 'nowrap',
        border: '1px solid var(--color-border)',
        background: external ? 'rgba(124,58,237,0.10)' : 'transparent',
        color: external ? 'var(--color-text-primary)' : 'var(--color-text-muted)',
      }}
    >
      {external ? 'External' : 'Internal'}
    </span>
  );
}
