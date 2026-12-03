import type { NetCabinetConfiguration, NetFieldSpec } from '@shared';
import { FieldInput } from './AttributeFields';
import s from './MapCreationForm.module.css';

export const DEFAULT_CABINET_CONFIG: NetCabinetConfiguration = { mode: 'standard', connector: 'SC', polish: 'APC' };

export function cabinetSummary(capacity: number, config: NetCabinetConfiguration) {
  const custom = config.mode === 'custom';
  const defaultAdapter = config.connector === 'SC' ? 'simplex' : 'duplex';
  const adapter = custom ? config.adapter ?? defaultAdapter : defaultAdapter;
  const adapters = custom ? config.adapters_per_tray ?? 12 : 12;
  const portsPerAdapter = adapter === 'duplex' ? 2 : 1;
  const portsPerTray = adapters * portsPerAdapter;
  const trays = (custom ? config.termination_trays : undefined) ?? Math.ceil(capacity / portsPerTray);
  const spliceCapacity = custom ? config.splice_capacity ?? 24 : 24;
  const distribution = (custom ? config.distribution_trays : undefined) ?? Math.ceil(capacity / spliceCapacity);
  const additional = custom ? config.additional_trays ?? 0 : 0;
  const positions = trays * portsPerTray;
  const error = ![adapters, trays, distribution, additional].every(Number.isInteger) ||
    adapters < 1 || adapters > 48 || trays < 1 || trays > 576 ||
    positions < capacity || positions > 4096
    ? 'Termination positions must cover design capacity and total at most 4096.'
    : distribution * spliceCapacity < capacity || distribution > 576 || additional < 0 || additional > 576
      ? 'Distribution splice trays must cover design capacity. Use at most 576 trays of each kind.'
      : '';
  return { adapter, adapters, portsPerAdapter, portsPerTray, trays, spliceCapacity, distribution, additional, positions, error };
}

type Props = {
  capacity: string;
  onCapacity: (value: string) => void;
  config: NetCabinetConfiguration;
  onConfig: (value: NetCabinetConfiguration) => void;
  typeField?: { spec: NetFieldSpec; value: string; onChange: (value: string) => void };
  disabled: boolean;
};

export function CabinetCreationFields({ capacity, onCapacity, config, onConfig, typeField, disabled }: Props) {
  const summary = cabinetSummary(Number(capacity), config);
  const custom = config.mode === 'custom';
  const update = (values: Partial<NetCabinetConfiguration>) => onConfig({ ...config, ...values });
  const numeric = (label: string, key: 'adapters_per_tray' | 'termination_trays' | 'distribution_trays' | 'additional_trays', value: number, min: number, max: number) =>
    <label>{label}<input type="number" min={min} max={max} value={config[key] ?? ''} placeholder={String(value)}
      onChange={event => update({ [key]: event.target.value === '' ? undefined : Number(event.target.value) })} /></label>;
  return <>
    <fieldset className={s.attributeFields} disabled={disabled}>
      <legend>Cabinet configuration</legend>
      <div className={s.attributeColumns}>
        {typeField && <FieldInput {...typeField} />}
        <label>Design fibre capacity
          <select value={capacity} onChange={event => onCapacity(event.target.value)}>
            <option value="">Unconfigured</option>
            <option value="144">144F</option>
            <option value="288">288F</option>
            <option value="576">576F</option>
          </select>
        </label>
        {!!capacity && <label>Configuration mode
          <select value={config.mode} onChange={event => onConfig({ ...DEFAULT_CABINET_CONFIG,
            connector: config.connector, polish: config.polish, mode: event.target.value === 'custom' ? 'custom' : 'standard' })}>
            <option value="standard">Standard</option><option value="custom">Custom</option>
          </select>
        </label>}
      </div>
    </fieldset>
    {!!capacity && <>
      <fieldset className={s.attributeFields} disabled={disabled}>
        <legend>Connector configuration</legend>
        <div className={s.attributeColumns}>
          <div className={s.connectorOptions} role="group" aria-label="Connector type">
            <span>Connector type</span>
            <div className={s.cabinetChoices}>
            {(['SC', 'LC'] as const).map(connector => <button key={connector} type="button" aria-pressed={config.connector === connector}
              onClick={() => update({ connector, adapter: undefined })}>{connector}</button>)}
            </div>
          </div>
          <div className={s.connectorOptions} role="group" aria-label="Connector polish">
            <span>Connector polish</span>
            <div className={s.cabinetChoices}>
            {(['APC', 'UPC'] as const).map(polish => <button key={polish} type="button" aria-pressed={config.polish === polish}
              data-polish={polish} onClick={() => update({ polish })}>{polish}</button>)}
            </div>
          </div>
        </div>
      </fieldset>
      {custom && <fieldset className={s.attributeFields} disabled={disabled}>
        <legend>Tray and port configuration</legend>
        <div className={s.attributeColumns}>
          <label>Adapter configuration<select value={summary.adapter}
            onChange={event => update({ adapter: event.target.value === 'duplex' ? 'duplex' : 'simplex' })}>
            <option value="simplex">Simplex</option><option value="duplex">Duplex</option>
          </select></label>
          {numeric('Adapters per termination tray', 'adapters_per_tray', summary.adapters, 1, 48)}
          {numeric('Termination tray count', 'termination_trays', summary.trays, 1, 576)}
          <label>Splice capacity per tray<select value={summary.spliceCapacity}
            onChange={event => update({ splice_capacity: Number(event.target.value) as 12 | 24 | 48 })}>
            {[12, 24, 48].map(value => <option key={value} value={value}>{value}F</option>)}
          </select></label>
          {numeric('Distribution splice trays', 'distribution_trays', summary.distribution, 1, 576)}
          {numeric('Additional feeder splice trays', 'additional_trays', summary.additional, 0, 576)}
          <label>Tray arrangement<select value={config.arrangement ?? 'separate'}
            onChange={event => update({ arrangement: event.target.value === 'integrated' ? 'integrated' : 'separate' })}>
            <option value="separate">Separate</option><option value="integrated">Integrated</option>
          </select></label>
        </div>
      </fieldset>}
    </>}
  </>;
}

export function CabinetCreationSummary({ capacity, config }: Pick<Props, 'capacity' | 'config'>) {
  const summary = cabinetSummary(Number(capacity), config);
  return (
    <section className={s.cabinetCreationSummary} aria-label="Configuration summary">
        <h3>Configuration summary</h3>
        <dl className={s.cabinetCreationMetrics}>
          <div><dt>Design capacity</dt><dd>{capacity}F</dd></div>
          <div><dt>Connector</dt><dd>{config.connector}/{config.polish} · {summary.adapter}</dd></div>
          <div><dt>Termination trays</dt><dd>{summary.trays}</dd></div>
          <div><dt>Physical adapters</dt><dd>{summary.trays * summary.adapters}</dd></div>
          <div><dt>Adapters per tray</dt><dd>{summary.adapters}</dd></div>
          <div><dt>Fibre ports per tray</dt><dd>{summary.portsPerTray}</dd></div>
          <div><dt>Total termination positions</dt><dd>{summary.positions}</dd></div>
          <div><dt>Installed fibre ports</dt><dd>{Math.min(Number(capacity), summary.positions)}</dd></div>
          <div><dt>Unprovisioned positions</dt><dd>{Math.max(0, summary.positions - Number(capacity))}</dd></div>
          <div><dt>Splice trays</dt><dd>{summary.distribution + summary.additional} × {summary.spliceCapacity}F</dd></div>
          <div><dt>Distribution / feeder trays</dt><dd>{summary.distribution} / {summary.additional}</dd></div>
          {config.arrangement === 'integrated' && config.mode === 'custom' && <div><dt>Physical trays</dt>
            <dd>{Math.max(summary.trays, summary.distribution) + summary.additional}</dd></div>}
        </dl>
        {summary.error ? <p role="alert" className={s.attributeError}>{summary.error}</p> : <p role="status">Configuration valid</p>}
        <div className={s.terminationPreview} role="img" aria-label={`Termination tray preview: ${summary.adapters} adapters, ${summary.portsPerTray} fibre positions`}
          data-polish={config.polish}>
          {Array.from({ length: Math.max(0, Math.min(summary.adapters, 48)) }, (_, index) => <span key={index}
            title={`A${String(index + 1).padStart(2, '0')}`}>
            <i />{summary.portsPerAdapter === 2 && <i />}
          </span>)}
        </div>
    </section>
  );
}
