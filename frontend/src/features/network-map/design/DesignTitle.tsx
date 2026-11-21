// ============================================================
// OPSYN DESIGN — who the open design is, spread over the app's chrome:
//   DesignTitle     in the top bar beside the breadcrumb (the shell's
//                   designTitle slot): its project (a link) / its name
//   DesignStanding  at the right end of the design toolbar: the version
//                   (opens Versions) and the status
// The way back to the project is also the arrow at the top of the design
// panel. Up here they stay in view when the panel is hidden.
// ============================================================

import { createPortal } from 'react-dom';
import { Link } from 'react-router-dom';
import { History } from 'lucide-react';
import type { Design } from '@shared';
import { Badge } from '../../../components/ui';
import { useShellSlots } from '../../../layouts/ShellSlots';
import { DESIGN_STATUS_LABEL, DESIGN_STATUS_TONE } from './designFormat';
import d from './Design.module.css';

export function DesignTitle({ design }: { design: Design }) {
  const { designTitle: slot } = useShellSlots();
  if (!slot) return null;
  return createPortal(
    <div className={d.title}>
      <Link className={d.titleProject} to={`/projects/${design.project_id}`} title="Open the project">
        <span>{design.project_name ?? 'Project'}</span>
      </Link>
      <h1 className={d.titleName} tabIndex={-1} title={design.name}>{design.name}</h1>
    </div>,
    slot,
  );
}

/** The version (opens Versions) and the status, for the design toolbar's right end */
export function DesignStanding({ design, onVersions }: { design: Design; onVersions: () => void }) {
  const version = design.current_version ? `Version ${design.current_version.version_no}` : 'No version';
  return (
    <>
      <button type="button" className={d.titleVersion} onClick={onVersions} title="Versions and history">
        <History size={13} aria-hidden />{version}
      </button>
      <Badge tone={DESIGN_STATUS_TONE[design.status]} dot size="xs">{DESIGN_STATUS_LABEL[design.status]}</Badge>
    </>
  );
}
