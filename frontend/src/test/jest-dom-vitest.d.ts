// jest-dom's own vitest typings augment `Assertion<T>`, but Vitest 5's
// Assertion takes two type parameters, so that augmentation no longer merges
// and matchers such as toBeInTheDocument() stop type-checking. Vitest 5's
// Assertion extends `Matchers<R, T>`, which is the supported extension point.
// The type parameter list must match Vitest's exactly for the merge to apply.
import type { TestingLibraryMatchers } from '@testing-library/jest-dom/matchers';

declare module 'vitest' {
  // Empty on purpose: the members come from the extended interface.
  // eslint-disable-next-line @typescript-eslint/no-empty-object-type
  interface Matchers<R extends void | Promise<void> = void | Promise<void>, T = unknown>
    extends TestingLibraryMatchers<unknown, R> {}
}
