import { useRef } from 'react';
import { useMutation } from '@tanstack/react-query';
import { Button } from '../../components/ui';
import { collectionApi, collectionError } from './collection.api';
import s from './CollectionWorkspace.module.css';

export default function CollectionBriefPanel({ workId }: { workId: string }) {
  const key = useRef<string | null>(null);
  const request = useMutation({ mutationFn: () => {
    key.current ??= crypto.randomUUID();
    return collectionApi.delivery(workId, key.current);
  } });
  const brief = request.isSuccess ? request.data : undefined;
  return <section className={s.capture} aria-label="Collection instructions">
    <h2>Collection instructions</h2>
    <p>Check which form and assignment values to use before collecting evidence.</p>
    <Button variant="secondary" loading={request.isPending} disabled={request.isPending}
      onClick={() => request.mutate()}>
      {request.isError ? 'Retry collection instructions' : brief ? 'Refresh collection instructions' : 'Get collection instructions'}
    </Button>
    {request.isPending && <p role="status">Checking the form and your collection access…</p>}
    {request.isError && <p role="alert" className={s.error}>{collectionError(request.error)}</p>}
    {brief && <>
      <p role="status">Collection instructions checked.</p>
      <dl className={s.facts}>
        <div><dt>Form name</dt><dd>{brief.packet.form.title ?? 'Published collection form'}</dd></div>
        <div><dt>Form ID</dt><dd className={s.reference}>{brief.packet.form.id}</dd></div>
        <div><dt>Form version</dt><dd>{brief.packet.form.version}</dd></div>
      </dl>
      <p>Open this downloaded form in your collection app and enter these values exactly:</p>
      <dl className={s.facts}>
        {Object.entries(brief.packet.entry_values).map(([field, value]) =>
          <div key={field}><dt>{field}</dt><dd className={s.reference}>{value}</dd></div>)}
      </dl>
      <p>Capture {brief.packet.capture.position_field} within {brief.packet.capture.max_accuracy_m} m accuracy.</p>
      <p>Finish uploading the submission and its attachments, then retrieve it here for a separate review.</p>
    </>}
  </section>;
}
