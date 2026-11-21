import { collectionError } from './collection.api';

export const VIEW_SECONDS = 60;

/** Setup codes come back as images; an error body is a Blob too, so explain by status. */
export function setupError(error: unknown): string {
  const code = error && typeof error === 'object' && 'status' in error ? Number(error.status) : 0;
  if (code === 429) return 'Too many setup codes were requested. Try again in an hour.';
  if (code === 409) return 'This ODK App User is not active or was revoked on ODK Central. Replace it to onboard again.';
  if (code === 404) return 'No active ODK setup was found for this collector.';
  if (code === 503) return 'Setup codes are temporarily unavailable. Nothing was shown.';
  return collectionError(error);
}

/** Same-phone setup: an explicit, warned save of the PNG; the object URL is revoked right after the download. */
export async function saveSetupCode(load: () => Promise<Blob>) {
  const blob = await load();
  const url = URL.createObjectURL(blob);
  try {
    const link = document.createElement('a');
    link.href = url;
    link.download = 'odk-collect-setup.png';
    link.rel = 'noopener';
    document.body.appendChild(link);
    link.click();
    link.remove();
  } finally {
    // Revoking in the same task can cancel the download in some browsers; a second is enough to hand it over.
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}
