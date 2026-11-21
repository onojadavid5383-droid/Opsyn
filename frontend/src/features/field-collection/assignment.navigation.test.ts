import { describe, expect, it } from 'vitest';
import { resolveNav } from '../../layouts/navigation';

describe('collection assignment coordination navigation', () => {
  it('keeps coordinator records separate from assigned capture and review work', () => {
    const list = resolveNav('/field-collection/assignments', '');
    const record = resolveNav('/field-collection/assignments/00000000-0000-4000-8000-000000000001', '');
    const work = resolveNav('/field-collection/00000000-0000-4000-8000-000000000001', '');
    expect(list.page?.id).toBe('collection-assignments');
    expect(list.crumbs.at(-1)?.label).toBe('Assignments');
    expect(record.page?.id).toBe('collection-assignments');
    expect(record.crumbs.at(-1)?.label).toBe('Collection assignment');
    expect(work.page?.id).toBe('collection-assigned');
  });
});
