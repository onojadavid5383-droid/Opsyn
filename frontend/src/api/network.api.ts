// ============================================================
// OPSYN — Network GIS API (backend app/modules/network + app/modules/gis)
// Every call unwraps the {success, data} envelope. Types: @shared.
// ============================================================

import type {
  APIResponse, GisBounds, GisLayerRegistry, NetAsset, NetAssetPage, NetAssetSummary,
  NetAssetConnections, NetAssetType, NetBackfillResult, NetCable, NetCablePage, NetCatalogue,
  NetConnection, NetConnectionType, NetFibre, NetFibreStatus, NetLifecycleStatus, NetTrace,
  NetTimeline, NetTraceDirection, NetUtilisation, UploadTypeSpec, NetAssetSupport, NetCableDuct, NetDuct, NetDuctHit,
  NetPortList, NetPortPath, NetSpliceList, NetCapacity, NetClaim, NetClaimTarget,
  NetChangeKind, NetChangeSet, NetChangeSetStatus, NetChangeSetSummary,
  NetConnectionConfirmation, NetConnectionPreview, NetConnectionPreviewRequest, NetCabinetConfiguration,
} from '@shared';
import apiClient from './client';

export type NetworkSearchField = 'any' | 'code' | 'name';

export interface NetAssetPatch {
  asset_code?:       string;
  name?:             string | null;
  description?:      string | null;
  lifecycle_status?: NetLifecycleStatus;
  attributes?:       Record<string, unknown>;
  capacity?:         number | null;
  used_capacity?:    number | null;
}

export interface NetCablePatch {
  asset_code?:        string;
  name?:              string | null;
  description?:       string | null;
  lifecycle_status?:  NetLifecycleStatus;
  fiber_count?:       number | null;
  installation_type?: string | null;
  attributes?:        Record<string, unknown>;
}

/** A live device's port utilisation (6.2): used = allocated serving ports, total = serving ports. */
export interface LiveUtilisationPoint {
  id: string; asset_code: string; asset_type: string; name: string; status: string;
  used: number; total: number; utilisation_pct: number;
}

export const networkApi = {
  liveUtilisation: () =>
    apiClient.get<APIResponse<LiveUtilisationPoint[]>>('/network/utilisation').then(r => r.data.data),
  createDevice: (body: NetAssetPatch & {
    asset_type: string; geometry: { type: 'Point'; coordinates: [number, number] };
    cabinet_configuration?: NetCabinetConfiguration; cabinet_request_id?: string;
  }) =>
    apiClient.post<APIResponse<NetAsset>>('/network/assets', body).then(r => r.data.data),

  createCablePlaceholder: (body: { cable_category: string; name?: string; description?: string; attributes?: Record<string, unknown>; coordinates: [number, number][] }) => {
    const { coordinates, ...details } = body;
    return apiClient.post<APIResponse<NetCable>>('/network/cables', {
      ...details, geometry: { type: 'LineString', coordinates },
      lifecycle_status: 'PLANNED', attributes: { ...body.attributes, map_placeholder: true },
    }).then(r => r.data.data);
  },

  catalogue: () =>
    apiClient.get<APIResponse<NetCatalogue>>('/network/catalogue').then(r => r.data.data),

  cables: (params: { category?: string; status?: string; q?: string; page?: number; size?: number }) =>
    apiClient.get<APIResponse<NetCablePage>>('/network/cables', { params }).then(r => r.data.data),

  getCable: (id: string) =>
    apiClient.get<APIResponse<NetCable>>(`/network/cables/${id}`).then(r => r.data.data),

  updateCable: (id: string, patch: NetCablePatch) =>
    apiClient.patch<APIResponse<NetCable>>(`/network/cables/${id}`, patch).then(r => r.data.data),

  /** Its history from design to maintenance, in order (chunk 5.1) */
  timeline: (kind: 'asset' | 'cable' | 'duct', id: string) =>
    apiClient.get<APIResponse<NetTimeline>>(`/network/${kind}s/${id}/timeline`).then(r => r.data.data),

  // ── Containment and support (chunk 5.2) ──
  assetSupport: (id: string) =>
    apiClient.get<APIResponse<NetAssetSupport>>(`/network/assets/${id}/support`).then(r => r.data.data),
  setMount: (id: string, hostId: string | null) =>
    apiClient.put<APIResponse<NetAssetSupport>>(`/network/assets/${id}/mount`, { host_id: hostId }).then(r => r.data.data),
  cableDucts: (id: string) =>
    apiClient.get<APIResponse<NetCableDuct[]>>(`/network/cables/${id}/ducts`).then(r => r.data.data),
  setCableDucts: (id: string, ducts: { duct_id: string; subduct: number | null }[]) =>
    apiClient.put<APIResponse<NetCableDuct[]>>(`/network/cables/${id}/ducts`, { ducts }).then(r => r.data.data),
  getDuct: (id: string) =>
    apiClient.get<APIResponse<NetDuct>>(`/network/ducts/${id}`).then(r => r.data.data),
  searchDucts: (q: string) =>
    apiClient.get<APIResponse<NetDuctHit[]>>('/network/ducts', { params: { q } }).then(r => r.data.data),

  // ── Fibre and port paths (chunk 5.3) ──
  ports: (assetId: string) =>
    apiClient.get<APIResponse<NetPortList>>(`/network/assets/${assetId}/ports`).then(r => r.data.data),
  setPortFibre: (portId: string, cableId: string | null, fiberNo: number | null) =>
    apiClient.put<APIResponse<NetPortList>>(`/network/ports/${portId}/fibre`, { cable_id: cableId, fiber_no: fiberNo }).then(r => r.data.data),
  setPortPatch: (portId: string, peerPortId: string | null) =>
    apiClient.put<APIResponse<NetPortList>>(`/network/ports/${portId}/patch`, { peer_port_id: peerPortId }).then(r => r.data.data),
  portPath: (portId: string, direction?: import('@shared').NetPortTraceDirection) =>
    apiClient.get<APIResponse<NetPortPath>>(`/network/ports/${portId}/path`, { params: { direction } }).then(r => r.data.data),
  corePath: (cableId: string, fiberNo: number, direction: import('@shared').NetPortTraceDirection) =>
    apiClient.get<APIResponse<NetPortPath>>(`/network/cables/${cableId}/fibres/${fiberNo}/path`, { params: { direction } }).then(r => r.data.data),
  splices: (assetId: string) =>
    apiClient.get<APIResponse<NetSpliceList>>(`/network/assets/${assetId}/splices`).then(r => r.data.data),
  addSplice: (assetId: string, body: { a: { cable_id: string; fiber_no: number }; b: { cable_id: string; fiber_no: number };
    loss_db?: number | null; note?: string | null; tray_id?: string; position_no?: number }) =>
    apiClient.post<APIResponse<NetSpliceList>>(`/network/assets/${assetId}/splices`, body).then(r => r.data.data),
  addSpliceTray: (assetId: string, body: { tray_no: number; capacity: number }) =>
    apiClient.post<APIResponse<NetSpliceList>>(`/network/assets/${assetId}/splice-trays`, body).then(r => r.data.data),
  updateSplice: (spliceId: string, body: { loss_db: number | null; note: string | null }) =>
    apiClient.patch<APIResponse<NetSpliceList>>(`/network/splices/${spliceId}`, body).then(r => r.data.data),
  removeSplice: (spliceId: string) =>
    apiClient.delete<APIResponse<NetSpliceList>>(`/network/splices/${spliceId}`).then(r => r.data.data),

  // ── Capacity measures and reservations (chunk 5.4) ──
  capacity: (kind: 'asset' | 'cable', id: string) =>
    apiClient.get<APIResponse<NetCapacity>>(`/network/${kind}s/${id}/capacity`).then(r => r.data.data),
  portClaims: (assetId: string) =>
    apiClient.get<APIResponse<Record<string, NetClaim>>>(`/network/assets/${assetId}/claims`).then(r => r.data.data),
  fibreClaims: (cableId: string) =>
    apiClient.get<APIResponse<Record<string, NetClaim>>>(`/network/cables/${cableId}/claims`).then(r => r.data.data),
  claim: (body: NetClaimTarget & { kind: 'RESERVED' | 'ALLOCATED'; owner: string; purpose?: string | null; expires_at?: string | null }) =>
    apiClient.post<APIResponse<NetClaim>>('/network/claims', body).then(r => r.data.data),
  releaseClaim: (id: string) => apiClient.delete(`/network/claims/${id}`).then(() => undefined),
  observe: (kind: 'asset' | 'cable', id: string, body: { value: number; source: 'field' | 'nms' | 'import'; observed_at?: string; note?: string | null }) =>
    apiClient.post(`/network/${kind}s/${id}/observations`, body).then(() => undefined),

  // ── Maintenance change sets (chunk 5.5) ──
  changeSets: (params: { status?: NetChangeSetStatus; task_id?: string; record_id?: string }) =>
    apiClient.get<APIResponse<NetChangeSetSummary[]>>('/network/change-sets', { params }).then(r => r.data.data),
  changeSet: (id: string) =>
    apiClient.get<APIResponse<NetChangeSet>>(`/network/change-sets/${id}`).then(r => r.data.data),
  openChangeSet: (ticket: string, title: string) =>
    apiClient.post<APIResponse<NetChangeSet>>('/network/change-sets', { ticket, title }).then(r => r.data.data),
  addChangeItem: (setId: string, body: { target: 'asset' | 'cable'; id: string; kind: NetChangeKind; proposed: Record<string, unknown>; reason: string }) =>
    apiClient.post<APIResponse<NetChangeSet>>(`/network/change-sets/${setId}/items`, body).then(r => r.data.data),
  removeChangeItem: (setId: string, itemId: string) =>
    apiClient.delete<APIResponse<NetChangeSet>>(`/network/change-sets/${setId}/items/${itemId}`).then(r => r.data.data),
  changeSetStep: (setId: string, step: 'submit' | 'decide' | 'publish' | 'withdraw', body?: { decision: 'APPROVE' | 'REJECT'; note?: string | null }) =>
    apiClient.post<APIResponse<NetChangeSet>>(`/network/change-sets/${setId}/${step}`, body ?? {}).then(r => r.data.data),

  // ── Topology (Phase 3) ──
  connections: (assetId: string) =>
    apiClient.get<APIResponse<NetAssetConnections>>(`/network/assets/${assetId}/connections`).then(r => r.data.data),

  trace: (assetId: string, direction: NetTraceDirection) =>
    apiClient.get<APIResponse<NetTrace>>(`/network/assets/${assetId}/trace`, { params: { direction } }).then(r => r.data.data),

  utilisation: (assetId: string) =>
    apiClient.get<APIResponse<NetUtilisation>>(`/network/assets/${assetId}/utilisation`).then(r => r.data.data),

  createConnection: (body: { source_asset_id: string; dest_asset_id: string; connection_type: NetConnectionType; via_cable_id?: string }) =>
    apiClient.post<APIResponse<NetConnection>>('/network/connections', body).then(r => r.data.data),

  previewConnection: (body: NetConnectionPreviewRequest) =>
    apiClient.post<APIResponse<NetConnectionPreview>>('/network/connections/preview', body).then(r => r.data.data),

  confirmConnection: (body: NetConnectionConfirmation) =>
    apiClient.post<APIResponse<NetConnectionConfirmation & { connection_id: string }>>('/network/connections/confirm', body)
      .then(r => r.data.data),

  deleteConnection: (id: string) =>
    apiClient.delete(`/network/connections/${id}`).then(() => undefined),

  fibres: (cableId: string) =>
    apiClient.get<APIResponse<NetFibre[]>>(`/network/cables/${cableId}/fibers`).then(r => r.data.data),

  setFibre: (cableId: string, fiberNo: number, status: NetFibreStatus) =>
    apiClient.patch<APIResponse<NetFibre>>(`/network/cables/${cableId}/fibers/${fiberNo}`, { status }).then(r => r.data.data),

  uploadTypes: () =>
    apiClient.get<APIResponse<UploadTypeSpec[]>>('/infrastructure/upload-types').then(r => r.data.data),

  uploadTemplate: (key: string) =>
    apiClient.get<Blob>(`/infrastructure/upload-types/${key}/template`, { responseType: 'blob' }).then(r => r.data),

  layers: () =>
    apiClient.get<APIResponse<GisLayerRegistry>>('/gis/layers').then(r => r.data.data),

  bounds: () =>
    apiClient.get<APIResponse<GisBounds>>('/gis/bounds').then(r => r.data.data),

  search: (q: string, field: NetworkSearchField = 'any', type?: NetAssetType, limit = 12) =>
    apiClient.get<APIResponse<NetAssetSummary[]>>('/network/search', { params: { q, field, type, limit } })
      .then(r => r.data.data),

  list: (params: { type?: string; status?: string; bbox?: string; q?: string; page?: number; size?: number; sort?: string; descending?: boolean }) =>
    apiClient.get<APIResponse<NetAssetPage>>('/network/assets', { params }).then(r => r.data.data),

  get: (id: string) =>
    apiClient.get<APIResponse<NetAsset>>(`/network/assets/${id}`).then(r => r.data.data),

  update: (id: string, patch: NetAssetPatch) =>
    apiClient.patch<APIResponse<NetAsset>>(`/network/assets/${id}`, patch).then(r => r.data.data),

  syncUploaded: () =>
    apiClient.post<APIResponse<NetBackfillResult>>('/network/assets/sync-uploaded').then(r => r.data.data),
};

/** Absolute tile URL template for MapLibre (the API base may be relative or absolute). */
export function tileUrlTemplate(registry: GisLayerRegistry): string {
  const base = (apiClient.defaults.baseURL ?? '').replace(/\/$/, '');
  const absolute = new URL(`${base}${registry.tiles.url_template}`, window.location.origin).toString();
  // URL() percent-encodes the braces; MapLibre needs them literal
  return `${decodeURI(absolute)}?rev=${registry.revision}`;
}

/** Only API requests get the bearer token — never basemap tile hosts. */
export function isApiUrl(url: string): boolean {
  const base = new URL((apiClient.defaults.baseURL ?? ''), window.location.origin).toString();
  return url.startsWith(base);
}
