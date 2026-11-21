// ============================================================
// OPSYN — Import keywords (chunk C.7, DC-32), a tab of the product catalogue.
// Each organisation names new and existing structures its own way, so the
// keywords are its own: per layer (poles, handholes, manholes) the attribute
// to read, the words meaning NEW (to be built and bought) and EXISTING
// (already in the network: reused, not bought), and the attribute holding an
// existing structure's asset code. Matching ignores case. Holders of
// catalogue.manage edit; everyone else reads. The server checks again.
// ============================================================

import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { catalogueApi, type ImportKeywordSetting } from '../../api/catalogue.api';
import { Button, Input } from '../../components/ui';
import s from './Catalogue.module.css';

const key = ['catalogue', 'import-keywords'] as const;

const words = (v: string) => v.split(',').map(w => w.trim()).filter(Boolean);

function errorText(err: unknown): string | null {
  if (!err) return null;
  const e = err as { status?: number; detail?: unknown; message?: string };
  if (e.status === 403) return "You don't have permission to change import keywords. Ask an administrator for catalogue access.";
  return typeof e.detail === 'string' ? e.detail : e.message ?? 'The change could not be saved.';
}

export function ImportKeywordsTab({ canManage }: { canManage: boolean }) {
  const list = useQuery({ queryKey: key, queryFn: catalogueApi.importKeywords });
  return (
    <>
      <p className={s.help}>
        When a design imports poles, handholes or manholes, these keywords say which structures are <strong>new</strong>
        {' '}(to be built and bought) and which <strong>already exist</strong> in the network (reused, not bought).
        Upper and lower case don't matter. With keywords set, every structure in the file must carry one of them, and an
        existing one must carry the asset code of a live structure of that type; otherwise the file is rejected, naming
        the row. Without keywords, imports work as before. Homepasses have no keywords.
      </p>
      {list.isLoading && <p className={s.help}>Loading…</p>}
      {list.isError && <p className={s.err} role="alert">{errorText(list.error)}</p>}
      {(list.data ?? []).map(setting => <LayerKeywords key={setting.layer_key} setting={setting} canManage={canManage} />)}
    </>
  );
}

function LayerKeywords({ setting, canManage }: { setting: ImportKeywordSetting; canManage: boolean }) {
  const qc = useQueryClient();
  const initial = () => ({
    attribute: setting.attribute ?? '', code: setting.code_attribute ?? '',
    fresh: setting.new_keywords.join(', '), existing: setting.existing_keywords.join(', '),
  });
  const [f, setF] = useState(initial);
  const [editing, setEditing] = useState(false);
  const done = () => { setEditing(false); void qc.invalidateQueries({ queryKey: key }); };
  const save = useMutation({
    mutationFn: () => catalogueApi.saveImportKeywords(setting.layer_key, {
      attribute: f.attribute, code_attribute: f.code, new_keywords: words(f.fresh), existing_keywords: words(f.existing),
    }),
    onSuccess: done,
  });
  const remove = useMutation({ mutationFn: () => catalogueApi.removeImportKeywords(setting.layer_key), onSuccess: done });
  const set = setting.attribute != null;
  const id = `kw-${setting.layer_key}`;
  return (
    <section className={s.panel} aria-labelledby={id}>
      <h3 id={id}>{setting.label}</h3>
      {!editing && (set ? (
        <dl>
          <dt>Attribute read</dt><dd><code>{setting.attribute}</code></dd>
          <dt>Means new</dt><dd>{setting.new_keywords.join(', ') || 'None'}</dd>
          <dt>Means existing</dt><dd>{setting.existing_keywords.join(', ') || 'None'}</dd>
          <dt>Asset code of an existing one</dt><dd><code>{setting.code_attribute}</code></dd>
          {setting.updated_at && <><dt>Last changed</dt>
            <dd>{new Date(setting.updated_at).toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' })}
              {setting.updated_by ? ` by ${setting.updated_by}` : ''}</dd></>}
        </dl>
      ) : <p className={s.help}>No keywords: {setting.label.toLowerCase()} are imported without being classified.</p>)}
      {canManage && !editing && (
        <div className={s.inline}>
          <Button onClick={() => { setF(initial()); setEditing(true); }}>{set ? 'Change keywords' : 'Set keywords'}</Button>
          {set && <Button variant="danger" loading={remove.isPending} onClick={() => remove.mutate()}>Remove keywords</Button>}
          {remove.isError && <p className={s.err} role="alert">{errorText(remove.error)}</p>}
        </div>
      )}
      {canManage && editing && (
        <form className={s.inline} aria-label={`${setting.label} import keywords`}
          onSubmit={e => { e.preventDefault(); save.mutate(); }}>
          <Input label="Attribute that says new or existing" value={f.attribute} placeholder="e.g. Status"
            onChange={v => setF(x => ({ ...x, attribute: v }))} />
          <Input label="Keywords meaning new (comma-separated)" value={f.fresh} placeholder="e.g. Proposed, New"
            onChange={v => setF(x => ({ ...x, fresh: v }))} />
          <Input label="Keywords meaning existing (comma-separated)" value={f.existing} placeholder="e.g. Existing"
            onChange={v => setF(x => ({ ...x, existing: v }))} />
          <Input label="Attribute with an existing one's asset code" value={f.code} placeholder="e.g. PoleID"
            onChange={v => setF(x => ({ ...x, code: v }))} />
          <Button type="submit" variant="primary" loading={save.isPending}>Save</Button>
          <Button onClick={() => setEditing(false)}>Cancel</Button>
          {save.isError && <p className={s.err} role="alert">{errorText(save.error)}</p>}
        </form>
      )}
    </section>
  );
}
