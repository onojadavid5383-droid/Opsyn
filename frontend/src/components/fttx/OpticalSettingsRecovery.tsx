import { malformedOpticalSettings, withStandardOpticalValue, type FttxSettings } from './fttxSettings';

/** Shown when a saved optical object (splitter library, fiber attenuation)
 * is malformed. It can't be edited here, so the run can't use it until the
 * user explicitly replaces it with the standard values. */
export function OpticalSettingsRecovery({ value, onChange }: { value: FttxSettings; onChange: (next: FttxSettings) => void }) {
  const broken = malformedOpticalSettings(value);
  if (!broken.length) return null;
  return (
    <div role="alert" style={{ display: 'flex', flexDirection: 'column', gap: 8, padding: '10px 12px', border: '1px solid var(--status-warning-fg)', borderRadius: 8, fontSize: 12, color: 'var(--text-primary)' }}>
      {broken.map(({ key, label }) => (
        <div key={key} style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
          <span>The saved {label} is not valid and can't be edited here, so it can't be used.</span>
          <button type="button" onClick={() => onChange(withStandardOpticalValue(value, key))}
            style={{ font: 'inherit', fontWeight: 600, padding: '4px 10px', borderRadius: 6, border: '1px solid var(--border)', background: 'var(--surface2)', color: 'inherit', cursor: 'pointer' }}>
            Use the standard {label}
          </button>
        </div>
      ))}
    </div>
  );
}
