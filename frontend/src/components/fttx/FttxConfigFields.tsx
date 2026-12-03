import { useId, useState } from 'react';
import { Input, Select } from '../ui';
import { ChevronDown, SlidersHorizontal, Settings2 } from 'lucide-react';
import { BOX_ROUTING_OPTIONS, CASCADE_OPTIONS, DEPLOYMENT_OPTIONS, NUMBER_LIMITS, PON_OPTIONS, type FttxSettings } from './fttxSettings';
import { ProjectLocationFields } from './ProjectLocationFields';
import styles from './FttxConfigFields.module.css';

interface Props {
  value: FttxSettings; onChange: (next: FttxSettings) => void; showProject?: boolean;
  unavailableDeployments?: string[];
}

const LABELS: Record<string, string> = {
  b2b_routing_mode:'Aerial box-to-box path',
  allow_documented_b2b_exceptions:'Allow documented cable-length exceptions',
  coverage_pct:'Coverage (%)', max_box_to_box_distance:'Maximum box-to-box distance (m)',
  max_box_to_customer_distance:'Maximum customer drop (m)', drop_length_tolerance:'Drop length tolerance (m)',
  snap_offset_distance:'Structure snap offset (m)', fat_offset_radius:'FAT placement radius (m)', splitter_pattern:'Splitter pattern',
  marker_interval_m:'Cable marker interval (m)', pole_max_spacing_m:'Maximum pole spacing (m)',
  pole_proposal_search_radius_m:'Pole proposal search radius (m)', ug_spacing_m:'Underground structure spacing (m)',
  ug_duct_diameter_mm:'Underground duct diameter (mm)', ug_duct_ways:'Underground duct ways', ug_spare_capacity_pct:'Spare duct capacity (%)',
  dr_spacing_m:'Drainage splitter spacing (m)', dr_duct_diameter_mm:'Drainage duct diameter (mm)', dr_duct_ways:'Drainage duct ways',
  olt_launch_power_dbm:'OLT launch power (dBm)',
  optical_splice_loss_db:'Splice loss (dB)', optical_connector_loss_db:'Connector loss (dB)',
  optical_engineering_margin_db:'Engineering margin (dB)', optical_margin_pass_db:'Pass margin threshold (dB)',
  optical_margin_marginal_db:'Marginal threshold (dB)',
  ug_design_mode:'Design mode', ug_optimisation_profile:'Optimisation profile', ug_crossing_method:'Road-crossing method',
  ug_allow_motorway_crossing:'Allow new duct crossings of motorways', ug_max_section_m:'Maximum duct section between chambers (m)',
  ug_significant_bend_deg:'Significant bend (°)', ug_max_cumulative_bend_deg:'Maximum cumulative bend between chambers (°)',
  ug_lane_width_m:'Lane width for road widths (m)', ug_road_edge_setback_m:'Corridor setback from the road edge (m)',
  ug_cost_alert_per_homepass:'Alert above this cost per homepass (0 = off)', ug_installation_method:'Installation method',
  ug_routing_mode:'Survey use (legacy setting)',
};
const CONFIG_TABS = ['Parameters', 'Advanced settings'] as const;
const NUMERIC = new Set(['ug_max_section_m','ug_significant_bend_deg','ug_max_cumulative_bend_deg','ug_lane_width_m','ug_road_edge_setback_m','ug_cost_alert_per_homepass','coverage_pct','max_box_to_box_distance','max_box_to_customer_distance','drop_length_tolerance','snap_offset_distance','fat_offset_radius','marker_interval_m','pole_max_spacing_m','pole_proposal_search_radius_m','ug_spacing_m','ug_duct_diameter_mm','ug_duct_ways','ug_spare_capacity_pct','dr_spacing_m','dr_duct_diameter_mm','dr_duct_ways','olt_launch_power_dbm','optical_splice_loss_db','optical_connector_loss_db','optical_engineering_margin_db','optical_margin_pass_db','optical_margin_marginal_db']);
const OPTIONS: Record<string, {label:string;value:string}[]> = {
  b2b_routing_mode: BOX_ROUTING_OPTIONS,
  ug_infrastructure_type:[{label:'Handhole',value:'handhole'},{label:'Manhole',value:'manhole'}],
  ug_routing_mode:[{label:'Assisted',value:'assisted'},{label:'Strict',value:'strict'}],
  ug_duct_type:[{label:'HDPE',value:'HDPE'},{label:'uPVC',value:'uPVC'},{label:'GI',value:'GI'},{label:'Microduct',value:'Microduct'}],
  dr_duct_type:[{label:'HDPE',value:'HDPE'},{label:'uPVC',value:'uPVC'},{label:'GI',value:'GI'},{label:'Microduct',value:'Microduct'}],
  ug_installation_method:[{label:'Duct (pulled)',value:'duct'},{label:'Duct (blown fibre)',value:'blown'},{label:'Direct buried',value:'direct_buried'}],
  ug_design_mode:[{label:'Automatic (strict with a survey = existing)',value:''},{label:'Existing infrastructure only',value:'existing'},{label:'Expansion (reuse, add what is missing)',value:'expansion'},{label:'Greenfield (new build, survey ignored)',value:'greenfield'}],
  ug_optimisation_profile:[{label:'Balanced',value:'balanced'},{label:'Minimum cost',value:'minimum_cost'},{label:'Maximum reuse',value:'maximum_reuse'}],
  ug_crossing_method:[{label:'Horizontal directional drilling (HDD)',value:'hdd'},{label:'Open cut',value:'open_cut'}],
  optical_budget_class:[{label:'B+',value:'B+'},{label:'C+',value:'C+'},{label:'D',value:'D'}],
};

export function FttxConfigFields({ value, onChange, showProject = true, unavailableDeployments = [] }: Props) {
  const idPrefix = useId();
  const [activeTab, setActiveTab] = useState<string | null>('Parameters');
  const [collapsedGroups, setCollapsedGroups] = useState<Set<string>>(() => new Set());
  const toggleGroup = (title: string) => setCollapsedGroups(current => {
    const next = new Set(current);
    if (next.has(title)) next.delete(title);
    else next.add(title);
    return next;
  });
  const set = (key: string, next: string | boolean) => {
    const updated = { ...value, [key]: next };
    if (key === 'deployment_type' || key === 'cascade_architecture') {
      if (updated.deployment_type !== 'aerial' || updated.cascade_architecture === 'legacy') {
        updated.b2b_routing_mode = 'road';
      }
    }
    if (key === 'deployment_type') {
      setCollapsedGroups(current => {
        const next = new Set(current);
        next.delete('Aerial network');
        next.delete('Underground network');
        next.delete('Drainage network');
        return next;
      });
    }
    onChange(updated);
  };
  const renderField = (key: string) => {
    const label = LABELS[key] ?? key.replaceAll('_',' ').replace(/^./, c => c.toUpperCase());
    if (typeof value[key] === 'boolean') return <label key={key} className={styles.checkboxField}>
      <input type="checkbox" checked={Boolean(value[key])} onChange={e => set(key, e.target.checked)} />
      {label}
    </label>;
    const options = OPTIONS[key];
    if (options) return <Select key={key} label={label} value={String(value[key] ?? '')} onChange={v=>set(key,v)} options={options}/>;
    const limits = NUMBER_LIMITS[key];
    return <Input key={key} label={label} type={!NUMERIC.has(key) ? 'text' : 'number'} min={limits?.min} max={limits?.max} step={limits?.step} value={String(value[key] ?? '')} onChange={v=>set(key,v)} placeholder={key==='splitter_pattern' ? '1x9,1x9,1x8' : undefined}/>;
  };
  const renderGroup = (title: string, content: React.ReactNode) => {
    const expanded = !collapsedGroups.has(title);
    const contentId = `${idPrefix}-${title.toLowerCase().replaceAll(/[^a-z0-9]+/g, '-')}`;
    return <section key={title} className={styles.configGroup}>
      <button type="button" className={styles.groupToggle} onClick={() => toggleGroup(title)} aria-expanded={expanded} aria-controls={contentId}>
        <span>{title}</span>
        <ChevronDown size={16} className={expanded ? styles.groupChevronExpanded : styles.groupChevron} aria-hidden="true" />
      </button>
      <div id={contentId} className={styles.groupContent} hidden={!expanded}>{content}</div>
    </section>;
  };
  const renderFields = (keys: string[]) => <div className={styles.fieldGrid}>{keys.map(renderField)}</div>;
  const tabContent: Record<(typeof CONFIG_TABS)[number], React.ReactNode> = {
    Parameters: <>
      {showProject && renderGroup('Project identity', <div className={`${styles.fieldGrid} ${styles.identityGrid}`}>
      <Input label="Project Name" value={String(value.project_name ?? '')} onChange={v=>set('project_name',v)} placeholder="e.g. Kokona Estate ? Phase 1" maxLength={200}/>
      <ProjectLocationFields value={value} onChange={onChange} />
      <Input label="Project Abbreviation" value={String(value.project_abbreviation ?? '')} onChange={v=>set('project_abbreviation',v)} placeholder="e.g. KKO" maxLength={10}/>
      </div>)}
      {renderGroup('Mode of deployment', <>
        <div className={styles.deploymentField}>
          <Select
            label="Deployment mode"
            value={String(value.deployment_type)}
            onChange={v => set('deployment_type', v)}
            options={DEPLOYMENT_OPTIONS.map(option => ({ ...option, disabled: unavailableDeployments.includes(option.value) }))}
          />
        </div>
        <div className={styles.networkGroups}>
          {value.deployment_type === 'aerial' && renderGroup('Aerial network', renderFields(
            value.cascade_architecture === 'legacy' ? ['allow_proposed_poles'] : ['b2b_routing_mode', 'allow_proposed_poles'],
          ))}
          {value.deployment_type === 'underground' && renderGroup('Underground network', renderFields([
            'ug_design_mode', 'ug_installation_method',
          ]))}
          {value.deployment_type === 'drainage' && renderGroup('Drainage network', renderFields([
            'dr_spacing_m', 'dr_duct_type', 'dr_duct_diameter_mm', 'dr_duct_ways',
          ]))}
        </div>
      </>)}
      {renderGroup('Architecture', <div className={`${styles.fieldGrid} ${styles.identityGrid}`}>
        <Select label="Cascade Architecture" value={String(value.cascade_architecture)} onChange={v => set('cascade_architecture', v)} options={CASCADE_OPTIONS} />
        {value.cascade_architecture !== 'legacy' && <Select label="PON Architecture" value={String(value.pon_architecture)} onChange={v => set('pon_architecture', v)} options={PON_OPTIONS} />}
        {renderField('coverage_pct')}
      </div>)}
      {renderGroup('Optical', renderFields(value.optical_enabled
        ? ['optical_enabled', 'optical_budget_class']
        : ['optical_enabled']))}
    </>,
    'Advanced settings': <>
      {renderGroup('Placement and cable limits', renderFields([
        'max_box_to_box_distance', 'max_box_to_customer_distance', 'drop_length_tolerance', 'snap_offset_distance',
        'fat_offset_radius', 'splitter_pattern', 'enable_closure_generation',
      ]))}
      {value.deployment_type === 'aerial' && renderGroup('Aerial tuning', renderFields([
        'marker_interval_m', 'pole_max_spacing_m', 'pole_proposal_search_radius_m',
      ]))}
      {value.deployment_type === 'underground' && renderGroup('Underground tuning', <>
        {renderFields([
          'ug_optimisation_profile', 'ug_crossing_method', 'ug_infrastructure_type', 'ug_routing_mode',
          'ug_spare_capacity_pct', 'ug_max_section_m', 'ug_significant_bend_deg', 'ug_max_cumulative_bend_deg',
          'ug_lane_width_m', 'ug_road_edge_setback_m', 'ug_allow_motorway_crossing', 'ug_cost_alert_per_homepass',
          'ug_spacing_m', 'ug_duct_type', 'ug_duct_diameter_mm', 'ug_duct_ways',
        ])}
        <p className={styles.note}>Duct sizes and chamber types come from the tenant catalogue. Spacing, duct type, diameter and ways are planning fallbacks. Follow manufacturer pulling limits when stricter.</p>
      </>)}
      {value.optical_enabled && renderGroup('Optical tuning', renderFields([
        'olt_launch_power_dbm', 'optical_splice_loss_db', 'optical_connector_loss_db', 'optical_engineering_margin_db',
        'optical_margin_pass_db', 'optical_margin_marginal_db',
      ]))}
      {renderGroup('Engineering exceptions', <>
        {renderFields(['allow_documented_b2b_exceptions'])}
        <p className={styles.note}>Enable for geographically unavoidable long hops. Over-limit cables are flagged for engineering sign-off.</p>
      </>)}
    </>,
  };
  return <div className={styles.categories}>{CONFIG_TABS.map(tab => {
      const Icon = tab === 'Parameters' ? SlidersHorizontal : Settings2;
      const summary = {
        Parameters: `${value.cascade_architecture === 'legacy' ? 'Legacy' : 'PCC cascade'} / ${value.coverage_pct}% coverage`,
        'Advanced settings': 'Engineering limits and design tuning',
      }[tab];
      const expanded = activeTab === tab;
      const panelId = `${idPrefix}-category-${tab.toLowerCase().replaceAll(' ', '-')}`;
      return <section key={tab} className={styles.category} data-expanded={expanded}>
        <button type="button" className={styles.categoryToggle} aria-expanded={expanded} aria-controls={panelId} onClick={() => setActiveTab(expanded ? null : tab)}>
          <span className={styles.categoryIcon}><Icon size={18} strokeWidth={1.6} /></span><span className={styles.categoryLabel}><strong>{tab}</strong><small>{summary}</small></span><ChevronDown size={18} className={expanded ? styles.groupChevronExpanded : styles.groupChevron} aria-hidden="true" />
        </button>
        <div id={panelId} className={styles.categoryContent} hidden={!expanded}>{tabContent[tab]}</div>
      </section>;
  })}</div>;
}
