import { useEffect, useRef, useState } from 'react';
import { Button, Modal } from '../../components/ui';
import { VIEW_SECONDS, setupError } from './setupCode';
import s from './CollectionWorkspace.module.css';

/**
 * Shows one setup code for VIEW_SECONDS, then removes it from the page. The image lives only in an object URL
 * that is revoked on expiry, close or unmount; nothing is written to browser storage or the query cache.
 */
export function SetupCodeView({ title, load, onClose }: { title: string; load: () => Promise<Blob>; onClose: () => void }) {
  const [url, setUrl] = useState<string | null>(null);
  const [left, setLeft] = useState(VIEW_SECONDS);
  const [state, setState] = useState<'loading' | 'shown' | 'closed' | 'failed'>('loading');
  const [error, setError] = useState<unknown>(null);
  const held = useRef<string | null>(null);
  const loader = useRef(load);

  function clear() {
    if (held.current) URL.revokeObjectURL(held.current);
    held.current = null;
    setUrl(null);
  }

  useEffect(() => {
    let live = true;
    loader.current().then(blob => {
      if (!live) return;
      held.current = URL.createObjectURL(blob);
      setUrl(held.current);
      setState('shown');
    }, failure => { if (live) { setError(failure); setState('failed'); } });
    return () => { live = false; if (held.current) URL.revokeObjectURL(held.current); held.current = null; };
  }, []);

  useEffect(() => {
    if (state !== 'shown') return;
    const timer = window.setTimeout(() => {
      if (left <= 1) { clear(); setState('closed'); } else setLeft(left - 1);
    }, 1000);
    return () => window.clearTimeout(timer);
  }, [state, left]);

  function close() { clear(); onClose(); }

  return <Modal open onClose={close} title={title}>
    <div className={s.evidence}>
      {state === 'loading' && <p role="status">Preparing the setup code…</p>}
      {state === 'failed' && <p role="alert" className={s.error}>{setupError(error)}</p>}
      {state === 'shown' && url && <>
        <img src={url} alt="ODK Collect setup code" width={280} height={280} referrerPolicy="no-referrer" />
        <p role="status">This code is a live sign-in for ODK Collect. It disappears from this page in {left} s.</p>
        <p>In ODK Collect: <strong>Add project → Configure with QR code</strong>, then scan this code.</p>
      </>}
      {state === 'closed' && <p role="status">The view closed. The credential is still valid until it is revoked.</p>}
      <Button variant="secondary" onClick={close}>{state === 'shown' ? 'Hide setup code' : 'Close'}</Button>
    </div>
  </Modal>;
}
