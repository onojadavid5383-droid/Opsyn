import { describe, expect, it } from 'vitest';
import { DEFAULT_FTTX_SETTINGS, malformedOpticalSettings, opticalJsonError, settingsFromConfig, settingsToConfig, withStandardOpticalValue } from './fttxSettings';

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

describe('malformed saved optical objects', () => {
  it('are detected from saved config instead of failing later on save', () => {
    const settings = settingsFromConfig({ optical_splitter_library: '{broken', optical_fiber_atten_db_per_km: { '1310': 0.4 } });
    expect(malformedOpticalSettings(settings)).toEqual([{ key: 'optical_splitter_library', label: 'optical splitter library' }]);
    expect(() => settingsToConfig(settings)).toThrow('Optical splitter library');
  });

  it('recover only by an explicit reset, leaving valid custom objects exactly as saved', () => {
    const custom = { '1310': 0.4, '1550': 0.21 };
    const settings = withStandardOpticalValue(settingsFromConfig({ optical_splitter_library: [], optical_fiber_atten_db_per_km: custom }), 'optical_splitter_library');
    expect(malformedOpticalSettings(settings)).toEqual([]);
    const config = settingsToConfig(settings);
    expect(config.optical_splitter_library).toEqual(JSON.parse(String(DEFAULT_FTTX_SETTINGS.optical_splitter_library)));
    expect(config.optical_fiber_atten_db_per_km).toEqual(custom);
  });

  it('missing optical objects use the established defaults', () => {
    expect(malformedOpticalSettings(settingsFromConfig({}))).toEqual([]);
  });
});
