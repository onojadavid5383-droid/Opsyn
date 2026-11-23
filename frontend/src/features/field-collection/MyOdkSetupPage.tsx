import { useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { Page, PageHeader } from '../../components/layout/Page';
import { Button, Modal } from '../../components/ui';
import { useAuthStore } from '../../store/auth.store';
import { collectionError } from './collection.api';
import { onboardingApi as api, type OwnIdentity } from './collection.onboarding.api';
import { SetupCodeView } from './SetupCodeView';
import { saveSetupCode, setupError } from './setupCode';
import s from './CollectionWorkspace.module.css';

/** The signed-in collector's own ODK Collect setup. Requests carry no identity id: the server uses the caller. */
export default function MyOdkSetupPage() {
  const tenant = useAuthStore(state => state.tenantId);
  const user = useAuthStore(state => state.user);
  const mine = useQuery({ queryKey: ['my-odk-setup', tenant, user?.id], queryFn: api.mine, retry: false, staleTime: 0 });
  const [showing, setShowing] = useState<OwnIdentity | null>(null);
  const [saving, setSaving] = useState<OwnIdentity | null>(null);
  const [saved, setSaved] = useState(false);
  const save = useMutation({
    mutationFn: (row: OwnIdentity) => saveSetupCode(() => api.mySetupCode(row.connection_id, true)),
    onSuccess: () => { setSaving(null); setSaved(true); },
    gcTime: 0,
  });
  const rows = mine.data ?? [];
  return <Page><PageHeader title="My ODK setup" lede="Set up ODK Collect on your phone for the field work assigned to you." />
    <section className={s.evidence} aria-labelledby="odk-how">
      <h2 id="odk-how">How to set up ODK Collect</h2>
      <ol>
        <li>Install ODK Collect on your phone.</li>
        <li><strong>Using another screen:</strong> open your setup code here, then in ODK Collect choose <strong>Add project → Configure with QR code</strong> and scan it.</li>
        <li><strong>On this phone only:</strong> save the code image, then in ODK Collect's QR scanner choose <strong>Import QR code</strong> and pick the saved image. Delete the image afterwards.</li>
      </ol>
      <p>Your setup code signs ODK Collect in as you. Do not share it. If your phone is lost or the code is exposed, tell your coordinator so they can replace it.</p>
    </section>
    {mine.isError ? <div role="alert" className={s.error}><p>{collectionError(mine.error)}</p>
      <Button variant="secondary" onClick={() => void mine.refetch()}>Try again</Button></div>
      : mine.isPending ? <p role="status">Checking your ODK setup…</p>
      : rows.length === 0 ? <p role="status">You have no ODK setup yet. Your coordinator creates it when you are assigned field collection.</p>
      : rows.map(row => <section key={row.id} className={s.evidence} aria-label={`ODK setup on ${row.profile_id}`}>
          <h2>Connection {row.profile_id}</h2>
          {row.state === 'ACTIVE' ? <>
            <p>Your ODK App User is active.</p>
            <Button variant="primary" onClick={() => { setSaved(false); setShowing(row); }}>Show my setup code</Button>
            <Button variant="secondary" onClick={() => { save.reset(); setSaved(false); setSaving(row); }}>Save code image for this phone</Button>
          </> : row.state === 'PROVISIONING' ? <p>Your coordinator is still creating your ODK App User. Check back shortly.</p>
            : <p>Access for your previous ODK App User is being revoked. Your coordinator will give you a new setup.</p>}
        </section>)}
    {saved && <p role="status">The setup code image was saved. Import it in ODK Collect, then delete the image from your phone.</p>}
    {showing && <SetupCodeView title="My ODK Collect setup code" load={() => api.mySetupCode(showing.connection_id)} onClose={() => setShowing(null)} />}
    <Modal open={Boolean(saving)} onClose={() => { if (!save.isPending) setSaving(null); }} title="Save your setup code image?" closeOnBackdrop={!save.isPending}>
      {saving && <div className={s.evidence}>
        <p>The image is a live sign-in for ODK Collect until your coordinator revokes it. Anyone with the image can submit as you.
          Save it only on your own phone, import it right away, then delete it. This save is recorded.</p>
        {save.isError && <p role="alert" className={s.error}>{setupError(save.error)}</p>}
        <Button loading={save.isPending} disabled={save.isPending} onClick={() => save.mutate(saving)}>I understand — save the image</Button>
        <Button variant="secondary" disabled={save.isPending} onClick={() => setSaving(null)}>Cancel</Button>
      </div>}
    </Modal>
  </Page>;
}
