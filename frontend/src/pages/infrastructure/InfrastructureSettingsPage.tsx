// ============================================================
// OPSYN — InfrastructureSettingsPage
// S4.3.2: Monitoring configs, alert rules, port inventory.
// 6.2 (DC-3): all three are retired legacy registers, shown read-only as history. The server refuses changes (410)
// and the scheduled jobs that read and wrote them are stopped. Monitoring of the live network is planned with the
// virtual cabinet (section 5); live port capacity is on each asset's Capacity section on the network map.
// ============================================================

import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { infrastructureApi } from '../../api/index';
import type { InfraMonitoringConfig, InfraAlertRule } from '@shared';
import { Tabs } from '../../components/ui';
import { GlassSelect } from '../../components/glass';
import { Page, PageHeader } from '../../components/layout/Page';

// ── Shared primitives (inline to avoid cross-page imports) ───
const card = (extra?: React.CSSProperties): React.CSSProperties => ({
  background: 'var(--bg2)', border: '1px solid var(--wire)',
  borderRadius: 12, padding: 16, position: 'relative', overflow: 'hidden', ...extra,
});
const badge = (c: string, bg: string): React.CSSProperties => ({
  display: 'inline-flex', alignItems: 'center', gap: 5, padding: '2px 8px',
  borderRadius: 20, fontSize: 10, fontWeight: 700, letterSpacing: '.06em',
  textTransform: 'uppercase', color: c, background: bg, whiteSpace: 'nowrap',
});
const dot: React.CSSProperties = {
  width: 6, height: 6, borderRadius: '50%', background: 'currentColor',
};

// ─────────────────────────────────────────────────────────────
export default function InfrastructureSettingsPage() {
  const [tab, setTab] = useState<'monitoring' | 'rules' | 'ports'>('monitoring');

  // ── Monitoring configs ────────────────────────────────────
  const { data: configs = [], isLoading: configsLoading } = useQuery<InfraMonitoringConfig[]>({
    queryKey: ['infra', 'monitoring-configs'],
    queryFn: () => infrastructureApi.listMonitoringConfigs() as any,
  });

  // ── Alert rules ───────────────────────────────────────────
  const { data: rules = [], isLoading: rulesLoading } = useQuery<InfraAlertRule[]>({
    queryKey: ['infra', 'alert-rules'],
    queryFn: () => infrastructureApi.listAlertRules() as any,
  });

  // ── Port inventory ────────────────────────────────────────
  const [selectedNodeId, setSelectedNodeId] = useState<string>('');
  const { data: nodesData } = useQuery({
    queryKey: ['infra', 'nodes'],
    queryFn: () => infrastructureApi.listNodes({ size: 200 }) as any,
  });
  const nodes: any[] = (nodesData as any)?.items ?? nodesData ?? [];

  const { data: ports = [], isLoading: portsLoading } = useQuery<any[]>({
    queryKey: ['infra', 'ports', selectedNodeId],
    queryFn: () => selectedNodeId ? infrastructureApi.listPorts(selectedNodeId) : Promise.resolve([]),
    enabled: !!selectedNodeId,
  });

  const SEV_COLOR = (s: string) => s === 'critical' ? 'var(--rose)' : 'var(--amber)';
  const TH: React.CSSProperties = { textAlign: 'left', fontSize: 9, fontWeight: 700, letterSpacing: '.1em', textTransform: 'uppercase', color: 'var(--chalk3)', padding: '9px 14px', borderBottom: '1px solid var(--wire)' };
  const TD: React.CSSProperties = { padding: '10px 14px', borderBottom: '1px solid var(--wire)', fontSize: 12 };

  return (
    <Page>
        <PageHeader title="Infrastructure settings" lede="Monitoring configs · alert rules · port inventory (retired, read-only)" />
        <div role="note" aria-label="Retired settings" style={{ ...card(), marginBottom: 12, fontSize: 13, color: 'var(--chalk2)' }}>
          <strong style={{ color: 'var(--chalk)' }}>These legacy registers are retired and read-only.</strong>{' '}
          They monitored the old sites and nodes, which the live network has replaced, so they no longer run and can't be
          changed. Live port capacity is on each asset's Capacity section on the network map; monitoring of the live
          network is planned with the virtual cabinet work.
        </div>
        <Tabs
          label="Settings sections"
          idPrefix="infra-settings"
          value={tab}
          onChange={setTab}
          items={[
            { value: 'monitoring', label: 'Monitoring configs' },
            { value: 'rules',      label: 'Alert rules' },
            { value: 'ports',      label: 'Port inventory' },
          ]}
        />

        <div role="tabpanel" id="infra-settings-panel" aria-labelledby={`infra-settings-tab-${tab}`}>
        {/* ── MONITORING CONFIGS ── */}
        {tab === 'monitoring' && (
          <>
            <div style={card({ padding: 0 })}>
              <div style={{ overflowX: 'auto' }} tabIndex={0} role="region" aria-label="Monitoring configs">
                <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                  <thead><tr>
                    {['Entity Type', 'Entity ID', 'Warn %', 'Critical %', 'Interval', 'Channels', 'Active'].map(h => <th key={h} style={TH}>{h}</th>)}
                  </tr></thead>
                  <tbody>
                    {configsLoading
                      ? <tr><td colSpan={7} style={{ ...TD, textAlign: 'center', padding: 40, color: 'var(--chalk3)' }}>Loading…</td></tr>
                      : (configs as InfraMonitoringConfig[]).length === 0
                        ? <tr><td colSpan={7} style={{ ...TD, textAlign: 'center', padding: 40, color: 'var(--chalk3)' }}>The legacy register held no monitoring configs</td></tr>
                        : (configs as InfraMonitoringConfig[]).map(c => (
                          <tr key={c.id}>
                            <td style={{ ...TD, color: 'var(--chalk)' }}><span style={badge('var(--cyan)', 'rgba(6,182,212,.1)')}>{c.entity_type}</span></td>
                            <td style={{ ...TD, fontFamily: 'var(--mono)', fontSize: 11, color: 'var(--chalk3)' }}>{c.entity_id.slice(0, 12)}…</td>
                            <td style={{ ...TD, color: 'var(--amber)', fontWeight: 700 }}>{c.warn_threshold_pct}%</td>
                            <td style={{ ...TD, color: 'var(--rose)', fontWeight: 700 }}>{c.critical_threshold_pct}%</td>
                            <td style={{ ...TD, color: 'var(--chalk3)' }}>{c.check_interval_minutes} min</td>
                            <td style={TD}>{(c.alert_channels ?? []).map(ch => <span key={ch} style={{ ...badge('var(--violet)', 'rgba(139,92,246,.1)'), marginRight: 4 }}>{ch}</span>)}</td>
                            <td style={TD}><span style={dot && badge(c.is_active ? 'var(--green)' : 'var(--chalk3)', c.is_active ? 'rgba(74,222,128,.1)' : 'rgba(148,163,184,.1)')}><span style={dot} />{c.is_active ? 'on' : 'off'}</span></td>
                          </tr>
                        ))
                    }
                  </tbody>
                </table>
              </div>
            </div>
          </>
        )}

        {/* ── ALERT RULES ── */}
        {tab === 'rules' && (
          <>
            <div style={card({ padding: 0 })}>
              <div style={{ overflowX: 'auto' }} tabIndex={0} role="region" aria-label="Alert rules">
                <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                  <thead><tr>
                    {['Name', 'Condition', 'Threshold', 'Severity', 'Action', 'Active'].map(h => <th key={h} style={TH}>{h}</th>)}
                  </tr></thead>
                  <tbody>
                    {rulesLoading
                      ? <tr><td colSpan={6} style={{ ...TD, textAlign: 'center', padding: 40, color: 'var(--chalk3)' }}>Loading…</td></tr>
                      : (rules as InfraAlertRule[]).length === 0
                        ? <tr><td colSpan={6} style={{ ...TD, textAlign: 'center', padding: 40, color: 'var(--chalk3)' }}>The legacy register held no alert rules</td></tr>
                        : (rules as InfraAlertRule[]).map(r => (
                          <tr key={r.id}>
                            <td style={{ ...TD, fontWeight: 600, color: 'var(--chalk)' }}>{r.name}</td>
                            <td style={{ ...TD, fontFamily: 'var(--mono)', fontSize: 11 }}>{r.condition_field} {r.operator}</td>
                            <td style={{ ...TD, fontFamily: 'var(--mono)', fontWeight: 700, color: 'var(--cyan)' }}>{Number(r.threshold_value).toFixed(1)}</td>
                            <td style={TD}><span style={badge(SEV_COLOR(r.severity), `${SEV_COLOR(r.severity)}1a`)}>{r.severity}</span></td>
                            <td style={TD}><span style={badge('var(--violet)', 'rgba(139,92,246,.1)')}>{r.action_type}</span></td>
                            <td style={TD}><span style={badge(r.is_active ? 'var(--green)' : 'var(--chalk3)', r.is_active ? 'rgba(74,222,128,.1)' : 'rgba(148,163,184,.1)')}><span style={dot} />{r.is_active ? 'on' : 'off'}</span></td>
                          </tr>
                        ))
                    }
                  </tbody>
                </table>
              </div>
            </div>
          </>
        )}

        {/* ── PORT INVENTORY ── */}
        {tab === 'ports' && (
          <>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
              <GlassSelect value={String(selectedNodeId)} onChange={v => setSelectedNodeId(v)} options={[...nodes.map((n: any) => ({ value: String(n.id), label: `${n.name} (${n.node_type})` }))]} placeholder={'— Select a node —'} ariaLabel="Node" compact />
            </div>

            {!selectedNodeId ? (
              <div style={{ ...card(), textAlign: 'center', padding: 40, color: 'var(--chalk3)', fontSize: 13 }}>
                Select a node above to view its port inventory
              </div>
            ) : (
              <div style={card({ padding: 0 })}>
                <div style={{ overflowX: 'auto' }} tabIndex={0} role="region" aria-label="Port inventory">
                  <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                    <thead><tr>
                      {['Port #', 'Type', 'Used', 'Total', 'Utilisation', 'Status', 'Last Synced'].map(h => <th key={h} style={TH}>{h}</th>)}
                    </tr></thead>
                    <tbody>
                      {portsLoading
                        ? <tr><td colSpan={7} style={{ ...TD, textAlign: 'center', padding: 40, color: 'var(--chalk3)' }}>Loading ports…</td></tr>
                        : (ports as any[]).length === 0
                          ? <tr><td colSpan={7} style={{ ...TD, textAlign: 'center', padding: 40, color: 'var(--chalk3)' }}>No ports found for this node</td></tr>
                          : (ports as any[]).map(p => {
                            const pct  = p.utilisation_pct ?? 0;
                            const barC = pct >= 90 ? 'var(--rose)' : pct >= 70 ? 'var(--amber)' : 'var(--green)';
                            return (
                              <tr key={p.id}>
                                <td style={{ ...TD, fontFamily: 'var(--mono)', color: 'var(--chalk)' }}>{p.port_number}</td>
                                <td style={TD}><span style={badge('var(--cyan)', 'rgba(6,182,212,.1)')}>{p.port_type}</span></td>
                                <td style={{ ...TD, fontFamily: 'var(--mono)', color: 'var(--chalk2)' }}>{p.used_capacity}</td>
                                <td style={{ ...TD, fontFamily: 'var(--mono)', color: 'var(--chalk3)' }}>{p.total_capacity}</td>
                                <td style={{ ...TD, minWidth: 140 }}>
                                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                                    <div style={{ flex: 1, height: 6, background: 'var(--wire)', borderRadius: 3, overflow: 'hidden' }}>
                                      <div style={{ width: `${pct}%`, height: '100%', background: barC, borderRadius: 3, transition: 'width .3s' }} />
                                    </div>
                                    <span style={{ fontSize: 11, fontFamily: 'var(--mono)', color: barC, minWidth: 34, textAlign: 'right' }}>{pct}%</span>
                                  </div>
                                </td>
                                <td style={TD}><span style={badge(p.status === 'active' ? 'var(--green)' : 'var(--rose)', p.status === 'active' ? 'rgba(74,222,128,.1)' : 'rgba(244,63,94,.1)')}><span style={dot} />{p.status}</span></td>
                                <td style={{ ...TD, fontSize: 11, color: 'var(--chalk3)' }}>
                                  {p.last_synced_at ? new Date(p.last_synced_at).toLocaleString('en-GB', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }) : '—'}
                                </td>
                              </tr>
                            );
                          })
                      }
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </>
        )}
        </div>

    </Page>
  );
}
