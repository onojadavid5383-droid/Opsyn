import { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { autoUpdate, FloatingFocusManager, FloatingPortal, offset, shift, size, useDismiss, useFloating, useInteractions, useRole } from '@floating-ui/react';
import { Download, Upload } from 'lucide-react';
import type { Design } from '@shared';
import { designApi } from '../../../api/design.api';
import { triggerDownload } from '../../../utils';
import { designError, isEditable } from './designFormat';
import { DesignImportDialog } from './DesignPanel';
import d from './Design.module.css';

export function DesignFileTools({ design }: { design: Design }) {
  const [importOpen, setImportOpen] = useState(false);
  const editable = isEditable(design.status);
  const { refs, floatingStyles, context } = useFloating({
    open: editable && importOpen,
    onOpenChange: setImportOpen,
    placement: 'bottom-start',
    strategy: 'fixed',
    whileElementsMounted: autoUpdate,
    middleware: [offset({ mainAxis: 3, crossAxis: 16 }), shift({ padding: 8 }), size({
      padding: 8,
      apply({ availableHeight, elements }) {
        elements.floating.style.setProperty('--import-available-height', `${Math.max(0, availableHeight)}px`);
      },
    })],
  });
  const dismiss = useDismiss(context);
  const role = useRole(context, { role: 'dialog' });
  const { getReferenceProps, getFloatingProps } = useInteractions([dismiss, role]);
  const exportKmz = useMutation({
    mutationFn: () => designApi.exportKmz(design.id),
    onSuccess: blob => {
      const name = design.name.trim().replace(/[^\p{L}\p{N}_-]+/gu, '-').replace(/^-+|-+$/g, '');
      triggerDownload(blob, `${name || 'design'}.kmz`);
    },
  });

  return (
    <div className={d.fileTools} role="group" aria-label="Design files">
      <button ref={refs.setReference} type="button" className={d.toolBtn} disabled={!editable}
        {...getReferenceProps({ onClick: () => setImportOpen(open => !open) })}>
        <Upload size={16} aria-hidden />Import
      </button>
      <button type="button" className={d.toolBtn} disabled={exportKmz.isPending} onClick={() => exportKmz.mutate()}>
        <Download size={16} aria-hidden />{exportKmz.isPending ? 'Exporting…' : 'Export KMZ'}
      </button>
      {exportKmz.isError && <span role="alert" className={d.exportError}>{designError(exportKmz.error, "Couldn't export the design.")}</span>}
      {editable && importOpen && (
        <FloatingPortal>
          <FloatingFocusManager context={context} modal={false}>
            <div ref={refs.setFloating} style={floatingStyles} className={d.importDialog}
              {...getFloatingProps({ 'aria-label': 'Import input layers' })}>
              <DesignImportDialog design={design} onClose={() => setImportOpen(false)} />
            </div>
          </FloatingFocusManager>
        </FloatingPortal>
      )}
    </div>
  );
}
