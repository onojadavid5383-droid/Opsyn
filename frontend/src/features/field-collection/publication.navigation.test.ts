import { describe, expect, it } from 'vitest';
import { resolveNav } from '../../layouts/navigation';

describe('publication navigation', () => {
  it('keeps publication records under their own subpage and names the record correctly', () => {
    const list = resolveNav('/field-collection/publications', '');
    const record = resolveNav('/field-collection/publications/00000000-0000-4000-8000-000000000001', '');
    expect(list.page?.id).toBe('collection-publications');
    expect(list.crumbs.at(-1)?.label).toBe('Form publications');
    expect(record.page?.id).toBe('collection-publications');
    expect(record.crumbs.at(-1)?.label).toBe('Form publication');
  });
});
