import { iso31661, iso31662 } from 'iso-3166';
import { useRegions } from '../../hooks';
import { Select } from '../ui';
import type { SelectOption } from '../ui/Select';
import type { FttxSettings } from './fttxSettings';

const countryNames = new Intl.DisplayNames(['en'], { type: 'region' });
const countries = iso31661.map(country => ({
  ...country,
  label: countryNames.of(country.alpha2) ?? country.name,
}));
const countryOptions = countries.map(({ alpha2, label }) => ({ value: alpha2, label }))
  .sort((a, b) => a.label.localeCompare(b.label, 'en'));

function withSavedValue(options: SelectOption[], value: string) {
  return value && !options.some(option => option.value === value)
    ? [{ label: value, value }, ...options]
    : options;
}

interface Props {
  value: FttxSettings;
  onChange: (settings: FttxSettings) => void;
}

export function ProjectLocationFields({ value, onChange }: Props) {
  const regions = useRegions();
  const region = String(value.region ?? '');
  const savedCountry = String(value.country ?? '');
  const state = String(value.state ?? '');
  const searchCountry = savedCountry.trim().toLowerCase();
  const country = countries.find(entry =>
    [entry.alpha2, entry.alpha3, entry.label, entry.name].some(name => name.toLowerCase() === searchCountry));
  const subdivisions = country ? iso31662.filter(entry => entry.code.startsWith(country.alpha2 + '-')) : [];
  const stateOptions = [...new Set(subdivisions.map(entry => entry.name))]
    .sort((a, b) => a.localeCompare(b, 'en'))
    .map(name => ({ label: name, value: name }));
  const selectedState = subdivisions.find(entry => entry.code === state.toUpperCase())?.name ?? state;
  const regionOptions = (regions.data ?? []).map(entry => ({ label: entry.name, value: entry.name }));

  return <>
    <Select
      label="Region"
      value={region}
      options={withSavedValue(regionOptions, region)}
      onChange={next => onChange({ ...value, region: next })}
      placeholder="Select a region"
      disabled={!regionOptions.length && !region}
      hint={regions.isPending ? 'Loading system regions…' : regions.isError
        ? 'Could not load system regions.' : regionOptions.length ? undefined : 'No regions have been created in Settings.'}
    />
    <Select
      label="Country"
      value={country?.alpha2 ?? savedCountry}
      options={withSavedValue(countryOptions, country?.alpha2 ?? savedCountry)}
      onChange={code => {
        if (code === (country?.alpha2 ?? savedCountry)) return;
        const next = countries.find(entry => entry.alpha2 === code);
        onChange({ ...value, country: next?.label ?? '', state: '' });
      }}
      placeholder="Select a country"
    />
    <Select
      label="State"
      value={selectedState}
      options={withSavedValue(stateOptions, selectedState)}
      onChange={next => onChange({ ...value, state: next })}
      placeholder="Select a state or province"
      disabled={!stateOptions.length && !selectedState}
      hint={!country ? 'Select a country first.' : !stateOptions.length ? 'No subdivisions are listed for this country.' : undefined}
    />
  </>;
}
