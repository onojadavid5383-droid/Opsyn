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

describe('underground settings (underground plan Phase 9)', () => {
  it('a cleared number field falls back to the saved or default value, never 0', () => {
    const settings = settingsFromConfig({ ug_spacing_m: 60 });
    settings.ug_spacing_m = '';
    settings.ug_max_section_m = '   ';
    const config = settingsToConfig(settings, { ug_spacing_m: 60 });
    expect(config.ug_spacing_m).toBe(60);
    expect(config.ug_max_section_m).toBe(150);
  });

  it('whole-number settings are sent as integers', () => {
    const settings = settingsFromConfig({});
    settings.ug_duct_ways = '4.6';
    settings.ug_spare_capacity_pct = '25';
    const config = settingsToConfig(settings);
    expect(config.ug_duct_ways).toBe(5);
    expect(Number.isInteger(config.ug_spare_capacity_pct)).toBe(true);
  });

  it('the new underground settings round-trip with their engine types', () => {
    const saved = { ug_design_mode: 'expansion', ug_optimisation_profile: 'minimum_cost', ug_crossing_method: 'open_cut',
                    ug_allow_motorway_crossing: true, ug_max_section_m: 120, ug_cost_alert_per_homepass: 450.5 };
    const config = settingsToConfig(settingsFromConfig(saved));
    expect(config).toMatchObject(saved);
    expect(settingsToConfig(settingsFromConfig({})).ug_allow_motorway_crossing).toBe(false);
    expect(settingsToConfig(settingsFromConfig({})).ug_design_mode).toBe('');
  });

  it('input limits match the server bounds (config_io)', async () => {
    const { NUMBER_LIMITS } = await import('./fttxSettings');
    expect(NUMBER_LIMITS.ug_duct_ways).toEqual({ min: 1, max: 48, step: 1 });
    expect(NUMBER_LIMITS.ug_spare_capacity_pct).toEqual({ min: 0, max: 90, step: 1 });
    expect(NUMBER_LIMITS.ug_spacing_m.min).toBe(10);
    expect(NUMBER_LIMITS.optical_engineering_margin_db.max).toBe(10);
    for (const [key, limit] of Object.entries(NUMBER_LIMITS)) {
      const value = Number(DEFAULT_FTTX_SETTINGS[key]);
      expect(value >= limit.min && value <= limit.max, key).toBe(true);
    }
  });
});
