import { describe, expect, it } from 'vitest';
import { opticalJsonError, settingsFromConfig, settingsToConfig } from './fttxSettings';

describe('Optical JSON settings', () => {
  it('formats saved objects without changing their values', () => {
    const config = { optical_fiber_atten_db_per_km: { '1310': 0.35, '1490': 0.25 } };
    const settings = settingsFromConfig(config);
    expect(String(settings.optical_fiber_atten_db_per_km)).toContain('\n');
    expect(settingsToConfig(settings).optical_fiber_atten_db_per_km).toEqual(config.optical_fiber_atten_db_per_km);
    expect(opticalJsonError(String(settings.optical_splitter_library))).toBeUndefined();
  });

  it.each(['{broken', 'null', '[]', '42', '"text"'])('rejects invalid object input: %s', value => {
    expect(opticalJsonError(value)).toBeTruthy();
    const settings = settingsFromConfig({});
    settings.optical_splitter_library = value;
    expect(() => settingsToConfig(settings, { optical_splitter_library: {} })).toThrow('Optical splitter library');
  });
});
