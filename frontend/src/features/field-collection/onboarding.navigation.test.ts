import { describe, expect, it } from 'vitest';
import { resolveNav } from '../../layouts/navigation';

describe('collector onboarding navigation (IF-4B.26C)', () => {
  it('gives coordinator setup and the collector\'s own setup their own pages, apart from assigned work', () => {
    const setup = resolveNav('/field-collection/setup', '');
    const mine = resolveNav('/field-collection/my-setup', '');
    const work = resolveNav('/field-collection/00000000-0000-4000-8000-000000000001', '');
    expect(setup.page?.id).toBe('collection-setup');
    expect(setup.crumbs.at(-1)?.label).toBe('Collector setup');
    expect(mine.page?.id).toBe('collection-my-setup');
    expect(mine.crumbs.at(-1)?.label).toBe('My ODK setup');
    expect(work.page?.id).toBe('collection-assigned');
  });
});
