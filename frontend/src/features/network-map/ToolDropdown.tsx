import { useState, type ReactNode, type MouseEvent } from 'react';
import { autoUpdate, flip, FloatingFocusManager, FloatingPortal, offset, shift, useDismiss, useFloating, useInteractions } from '@floating-ui/react';
import { ChevronDown } from 'lucide-react';
import d from './design/Design.module.css';

export function ToolDropdown({ label, icon, children, onActivate, active }: { label: string; icon: ReactNode; children: ReactNode; onActivate?: () => void; active?: boolean }) {
  const [open, setOpen] = useState(false);
  const { refs, floatingStyles, context } = useFloating({ open, onOpenChange: setOpen, placement: 'right-start', whileElementsMounted: autoUpdate,
    middleware: [offset(8), flip(), shift({ padding: 8 })] });
  const { getReferenceProps, getFloatingProps } = useInteractions([useDismiss(context)]);
  return <>
    <button ref={refs.setReference} type="button" className={`${d.paletteBtn} ${d.dropdownTrigger}`} aria-label={label} title={label}
      aria-expanded={open} aria-pressed={active} {...getReferenceProps({ onClick: () => { if (!open) onActivate?.(); setOpen(!open); } })}>
      {icon}<ChevronDown size={9} className={d.dropdownArrow} aria-hidden />
    </button>
    {open && <FloatingPortal><FloatingFocusManager context={context} modal={false} initialFocus={-1}>
      <section ref={refs.setFloating} style={floatingStyles} className={d.toolDropdown} aria-label={label} {...getFloatingProps({
        onClick: (event: MouseEvent<HTMLElement>) => {
          const target = event.target instanceof Element ? event.target.closest('button') : null;
          if (target?.matches('[aria-pressed], [role="radio"]') && !target.hasAttribute('disabled')) setOpen(false);
        },
      })}>
        {children}
      </section>
    </FloatingFocusManager></FloatingPortal>}
  </>;
}
