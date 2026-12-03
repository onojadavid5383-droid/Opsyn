// ============================================================
// OPSYN — Design API (backend app/modules/design, Network GIS Phase 4)
// Every call unwraps the {success, data} envelope. Types: @shared.
// ============================================================

import type {
  APIResponse, ApprovalOverview, DeploymentAction, DeploymentAdvanceResult, DeploymentItem, DeploymentProgress, DeploymentQuantities, MaterialMovement, PackageProposal, PromoteResult, ApprovalRequest, AuditEntry, BoqDiff, Design, DesignCompare, DesignRestoreResult, DesignVersionInfo, DesignBoq, DesignGenerateStatus, DesignImportResult, DesignInputLayer, DesignInputLayerKey,
  DesignInputUploadResult, DesignMethod, DesignOpLog, DesignOperationBody, DesignOpResult, DesignRoute, DesignSnap, DesignSnapKind,
  BoqChoices, DesignAssetChange, DesignReuse, DesignStatus, PricedBoq, DesignSummary, DesignValidation, ImportableRun, FieldSubmission,
} from '@shared';
import apiClient from './client';

export interface DesignPatch {
  name?:          string;
  description?:   string | null;
  status?:        Extract<DesignStatus, 'DRAFT' | 'MODIFIED'>;
  /** null clears it */
  boundary?:      { type: 'Polygon' | 'MultiPolygon'; coordinates: unknown } | null;
  engine_config?: Record<string, unknown>;
}

export type RouteEnd = { asset_id: string } | { lng: number; lat: number };

export interface MapProjectDesign {
  design_id: string;
  design_name: string;
  project_id: string;
  name: string;
  abbreviation: string | null;
  ticket_number: string | null;
  description: string | null;
  regions: string[];
  boundary: GeoJSON.MultiPolygon | null;
  bbox: [number, number, number, number] | null;
}

export const designApi = {
  mapProjects: (deployment: boolean) =>
    apiClient.get<APIResponse<MapProjectDesign[]>>('/design-map/projects', { params: { deployment } }).then(r => r.data.data),

  mapProjectFeatures: (id: string, deployment: boolean) =>
    apiClient.get<APIResponse<GeoJSON.FeatureCollection>>(`/design-map/projects/${id}/features`, {
      params: { deployment },
    }).then(r => r.data.data),

  list: (projectId: string) =>
    apiClient.get<APIResponse<Design[]>>(`/projects/${projectId}/designs`).then(r => r.data.data),

  create: (projectId: string, body: { name: string; description?: string; method?: DesignMethod; engine_config?: Record<string, unknown> }) =>
    apiClient.post<APIResponse<Design>>(`/projects/${projectId}/designs`, body).then(r => r.data.data),

  attachRun: (projectId: string, runId: string, name: string) =>
    apiClient.post<APIResponse<Design>>(`/projects/${projectId}/designs/from-run`, { name, method: 'auto' }, {
      params: { run_id: runId },
    }).then(r => r.data.data),

  get: (id: string) =>
    apiClient.get<APIResponse<Design>>(`/designs/${id}`).then(r => r.data.data),

  update: (id: string, patch: DesignPatch) =>
    apiClient.patch<APIResponse<Design>>(`/designs/${id}`, patch).then(r => r.data.data),

  remove: (id: string) => apiClient.delete(`/designs/${id}`).then(() => undefined),

  boundaryFromInputs: (id: string) =>
    apiClient.post<APIResponse<Design>>(`/designs/${id}/boundary/from-inputs`).then(r => r.data.data),

  inputs: (id: string) =>
    apiClient.get<APIResponse<DesignInputLayer[]>>(`/designs/${id}/inputs`).then(r => r.data.data),

  inputFeatures: (id: string, layer: DesignInputLayerKey) =>
    apiClient.get<APIResponse<GeoJSON.FeatureCollection & { truncated: boolean }>>(`/designs/${id}/inputs/${layer}`)
      .then(r => r.data.data),

  uploadInputs: (id: string, layer: DesignInputLayerKey, file: File, mode: 'replace' | 'append') => {
    const fd = new FormData();
    fd.append('file', file);
    return apiClient.post<APIResponse<DesignInputUploadResult>>(`/designs/${id}/inputs/${layer}`, fd, {
      params: { mode }, headers: { 'Content-Type': 'multipart/form-data' }, timeout: 120_000,
    }).then(r => r.data.data);
  },

  removeInputs: (id: string, layer: DesignInputLayerKey) =>
    apiClient.delete<APIResponse<{ removed: number }>>(`/designs/${id}/inputs/${layer}`).then(r => r.data.data),

  features: (id: string) =>
    apiClient.get<APIResponse<GeoJSON.FeatureCollection>>(`/designs/${id}/features`).then(r => r.data.data),

  exportKmz: (id: string) =>
    apiClient.get<Blob>(`/designs/${id}/export.kmz`, { responseType: 'blob', timeout: 120_000 }).then(r => r.data),

  reuses: (id: string) =>
    apiClient.get<APIResponse<DesignReuse[]>>(`/designs/${id}/reuses`).then(r => r.data.data),

  /** Reuse, proposed change or proposed retirement of live assets (chunk 1.5c) */
  assetChanges: (id: string) =>
    apiClient.get<APIResponse<DesignAssetChange[]>>(`/designs/${id}/asset-changes`).then(r => r.data.data),

  /** Priced BOQ of the working set, and the choices that shape it (chunks 2.4, 2.5) */
  boqPriced: (id: string) =>
    apiClient.get<APIResponse<PricedBoq>>(`/designs/${id}/boq-priced`).then(r => r.data.data),
  boqChoices: (id: string) =>
    apiClient.get<APIResponse<BoqChoices>>(`/designs/${id}/boq-choices`).then(r => r.data.data),
  loadBoqTemplate: (id: string, templateId: string) =>
    apiClient.post<APIResponse<BoqChoices>>(`/designs/${id}/boq-templates`, { template_id: templateId }).then(r => r.data.data),
  unloadBoqTemplate: (id: string, templateId: string) =>
    apiClient.delete<APIResponse<BoqChoices>>(`/designs/${id}/boq-templates/${templateId}`).then(r => r.data.data),
  addBoqAdjustment: (id: string, body: { kind: 'add' | 'exclude'; product_id: string; template_id?: string;
                                         quantity?: string; reason: string }) =>
    apiClient.post<APIResponse<BoqChoices>>(`/designs/${id}/boq-adjustments`, body).then(r => r.data.data),
  deleteBoqAdjustment: (id: string, adjustmentId: string) =>
    apiClient.delete<APIResponse<BoqChoices>>(`/designs/${id}/boq-adjustments/${adjustmentId}`).then(r => r.data.data),

  summary: (id: string) =>
    apiClient.get<APIResponse<DesignSummary>>(`/designs/${id}/summary`).then(r => r.data.data),

  boq: (id: string) =>
    apiClient.get<APIResponse<DesignBoq>>(`/designs/${id}/boq`, { timeout: 120_000 }).then(r => r.data.data),

  validate: (id: string) =>
    apiClient.post<APIResponse<DesignValidation>>(`/designs/${id}/validate`).then(r => r.data.data),

  validation: (id: string) =>
    apiClient.get<APIResponse<DesignValidation>>(`/designs/${id}/validation`).then(r => r.data.data),

  route: (id: string, from: RouteEnd, to: RouteEnd) =>
    apiClient.post<APIResponse<DesignRoute>>(`/designs/${id}/route`, { from, to }).then(r => r.data.data),

  // ── Auto design (Phase 5) ──
  generate: (id: string, body: { engine_config?: Record<string, unknown>; replace: boolean }) =>
    apiClient.post<APIResponse<DesignGenerateStatus>>(`/designs/${id}/generate`, body).then(r => r.data.data),

  generateStatus: (id: string) =>
    apiClient.get<APIResponse<DesignGenerateStatus | null>>(`/designs/${id}/generate/status`).then(r => r.data.data),

  cancelGenerate: (id: string) =>
    apiClient.post<APIResponse<DesignGenerateStatus>>(`/designs/${id}/generate/cancel`).then(r => r.data.data),

  importableRuns: (id: string) =>
    apiClient.get<APIResponse<ImportableRun[]>>(`/designs/${id}/importable-runs`).then(r => r.data.data),

  importRun: (id: string, runId: string, replace: boolean) =>
    apiClient.post<APIResponse<DesignImportResult>>(`/designs/${id}/import-run`, { run_id: runId, replace }, { timeout: 120_000 })
      .then(r => r.data.data),

  // ── Manual design (Phase 6) ──
  operate: (id: string, body: DesignOperationBody) =>
    apiClient.post<APIResponse<DesignOpResult>>(`/designs/${id}/operations`, body, { timeout: 60_000 }).then(r => r.data.data),

  undo: (id: string) =>
    apiClient.post<APIResponse<DesignOpResult>>(`/designs/${id}/operations/undo`).then(r => r.data.data),

  redo: (id: string) =>
    apiClient.post<APIResponse<DesignOpResult>>(`/designs/${id}/operations/redo`).then(r => r.data.data),

  operations: (id: string) =>
    apiClient.get<APIResponse<DesignOpLog>>(`/designs/${id}/operations`).then(r => r.data.data),

  snap: (id: string, body: { lng: number; lat: number; radius_m?: number; targets?: DesignSnapKind[] }) =>
    apiClient.post<APIResponse<DesignSnap>>(`/designs/${id}/snap`, body).then(r => r.data.data),

  // ── Versions and audit (Phase 8) ──
  versions: (id: string) =>
    apiClient.get<APIResponse<DesignVersionInfo[]>>(`/designs/${id}/versions`).then(r => r.data.data),

  saveVersion: (id: string, label: string) =>
    apiClient.post<APIResponse<{ saved: DesignVersionInfo; versions: DesignVersionInfo[] }>>(`/designs/${id}/versions`, { label })
      .then(r => r.data.data),

  versionFeatures: (id: string, no: number) =>
    apiClient.get<APIResponse<GeoJSON.FeatureCollection & { version_no: number }>>(`/designs/${id}/versions/${no}/features`)
      .then(r => r.data.data),

  compare: (id: string, from: number, to: number) =>
    apiClient.get<APIResponse<DesignCompare>>(`/designs/${id}/compare`, { params: { from, to } }).then(r => r.data.data),

  restore: (id: string, no: number) =>
    apiClient.post<APIResponse<DesignRestoreResult>>(`/designs/${id}/versions/${no}/restore`, undefined, { timeout: 120_000 })
      .then(r => r.data.data),

  history: (id: string) =>
    apiClient.get<APIResponse<AuditEntry[]>>(`/designs/${id}/history`).then(r => r.data.data),

  entityHistory: (entityId: string) =>
    apiClient.get<APIResponse<AuditEntry[]>>(`/network/history/${entityId}`).then(r => r.data.data),

  // ── Approval (Phase 9) ──
  approvals: (id: string) =>
    apiClient.get<APIResponse<ApprovalOverview>>(`/designs/${id}/approvals`).then(r => r.data.data),

  submitDesign: (id: string, note: string | null) =>
    apiClient.post<APIResponse<ApprovalRequest>>(`/designs/${id}/submit`, { note }).then(r => r.data.data),

  submitBoq: (id: string, note: string | null) =>
    apiClient.post<APIResponse<ApprovalRequest>>(`/designs/${id}/boq/submit`, { note }, { timeout: 120_000 }).then(r => r.data.data),

  reopen: (id: string) =>
    apiClient.post<APIResponse<{ status: string; version_no: number }>>(`/designs/${id}/reopen`).then(r => r.data.data),

  /** stepNo: the step the reviewer was looking at; the server refuses (409) if it has been decided meanwhile */
  decide: (requestId: string, decision: 'APPROVE' | 'REJECT', comment: string | null, stepNo?: number) =>
    apiClient.post<APIResponse<ApprovalRequest>>(`/approvals/${requestId}/decide`,
      { decision, comment, ...(stepNo ? { step_no: stepNo } : {}) }).then(r => r.data.data),

  withdraw: (requestId: string) =>
    apiClient.post<APIResponse<ApprovalRequest>>(`/approvals/${requestId}/withdraw`).then(r => r.data.data),

  comment: (requestId: string, body: { body: string; asset_id?: string; cable_id?: string; lng?: number; lat?: number }) =>
    apiClient.post<APIResponse<ApprovalRequest>>(`/approvals/${requestId}/comments`, body).then(r => r.data.data),

  resolveComment: (commentId: string, resolved: boolean) =>
    apiClient.patch<APIResponse<ApprovalRequest>>(`/approval-comments/${commentId}`, { resolved }).then(r => r.data.data),

  boqDiff: (requestId: string) =>
    apiClient.get<APIResponse<BoqDiff>>(`/approvals/${requestId}/boq-diff`).then(r => r.data.data),

  // ── Deployment (Phase 10) ──

  /** chunk 3.1: release a construction package; `expected` is what the user was shown (a change meanwhile is a 409) */
  /** `pick` (chunk 4.4) names this package's items and its name; without it everything not released yet is released */
  deploy: (id: string, note: string | null, expected?: { version_id: string | null; boq_id: string | null },
           pick?: { items: { kind: 'asset' | 'cable' | 'change'; id: string }[]; label?: string | null }) =>
    apiClient.post<APIResponse<DeploymentProgress>>(`/designs/${id}/deploy`, {
      note, expected_version_id: expected?.version_id ?? undefined, expected_boq_id: expected?.boq_id ?? undefined,
      items: pick?.items, label: pick?.label ?? undefined,
    }).then(r => r.data.data),
  /** Chunk 4.4 (DC-40): packages suggested for what is not released yet */
  packageProposals: (id: string) =>
    apiClient.get<APIResponse<PackageProposal[]>>(`/designs/${id}/deployment/proposals`).then(r => r.data.data),

  /** `pkg` (chunk 4.4) names one of the design's packages; without it the server picks the one in construction */
  deployment: (id: string, pkg?: string | null) =>
    apiClient.get<APIResponse<DeploymentProgress>>(`/designs/${id}/deployment`, { params: { package: pkg ?? undefined } }).then(r => r.data.data),
  /** Chunk 4.1: reported, verified and accepted quantities per released baseline line */
  deploymentQuantities: (id: string, pkg?: string | null) =>
    apiClient.get<APIResponse<DeploymentQuantities>>(`/designs/${id}/deployment/quantities`, { params: { package: pkg ?? undefined } }).then(r => r.data.data),
  /** Chunk 4.3: an inspection of the package (DC-38) */
  recordInspection: (id: string, body: { kind: string; result: 'PASS' | 'FAIL'; note?: string | null }, pkg?: string | null) =>
    apiClient.post<APIResponse<{ id: string }>>(`/designs/${id}/deployment/inspections`, body, { params: { package: pkg ?? undefined } }).then(r => r.data.data),
  /** Chunk 4.3: step 1 of evidence for an inspection or a defect fix (step 2: uploadEvidence) */
  declareCheckEvidence: (id: string, body: { filename: string; content_type: string; size_bytes: number; sha256: string;
                                             inspection_id?: string; defect_id?: string }) =>
    apiClient.post<APIResponse<{ id: string; status: string }>>(`/designs/${id}/deployment/check-evidence`, body).then(r => r.data.data),
  raiseDefect: (id: string, body: { severity: 'BLOCKING' | 'MINOR'; description: string }, pkg?: string | null) =>
    apiClient.post<APIResponse<{ id: string }>>(`/designs/${id}/deployment/defects`, body, { params: { package: pkg ?? undefined } }).then(r => r.data.data),
  /** Chunk 4.3 (DC-39): fix (note; evidence first), verify (not the fixer), waive (reason; asbuilt.accept) */
  defectAction: (id: string, defectId: string, action: 'fix' | 'verify' | 'waive', note?: string | null) =>
    apiClient.post<APIResponse<{ id: string; status: string }>>(`/designs/${id}/deployment/defects/${defectId}/${action}`, { note: note ?? null }).then(r => r.data.data),
  /** Chunk 4.2: material issued to the package, or returned from it, for one released BOQ line */
  recordMaterial: (id: string, body: { boq_item_id: string; kind: 'ISSUE' | 'RETURN'; quantity: string; note?: string | null; client_op_id?: string },
                   pkg?: string | null) =>
    apiClient.post<APIResponse<MaterialMovement>>(`/designs/${id}/deployment/materials`, body, { params: { package: pkg ?? undefined } }).then(r => r.data.data),

  acceptAsBuilt: (id: string, note: string | null, pkg?: string | null) =>
    apiClient.post<APIResponse<DeploymentProgress>>(`/designs/${id}/deployment/accept`, { note }, { params: { package: pkg ?? undefined } }).then(r => r.data.data),

  advance: (id: string, body: { items: DeploymentItem[]; action: DeploymentAction; note?: string | null; override_reason?: string | null }) =>
    apiClient.post<APIResponse<DeploymentAdvanceResult>>(`/designs/${id}/deployment/progress`, body).then(r => r.data.data),

  asBuilt: (id: string, body: { kind: DeploymentItem['kind']; id: string; geometry: GeoJSON.Point | GeoJSON.LineString; client_op_id?: string | null }) =>
    apiClient.post<APIResponse<DeploymentProgress>>(`/designs/${id}/deployment/asbuilt`, body).then(r => r.data.data),

  /** chunk C.9: the id on the installed device; once accepted it replaces the proposed code (kept as its project reference) */
  submitDeviceId: (id: string, body: { target_id: string; device_id: string; client_op_id?: string | null }) =>
    apiClient.post<APIResponse<FieldSubmission>>(`/designs/${id}/deployment/submissions`, {
      kind: 'DEVICE_ID', target_id: body.target_id, payload: { device_id: body.device_id }, client_op_id: body.client_op_id ?? null,
    }).then(r => r.data.data),

  /** chunk 3.2: review a field submission */
  acceptSubmission: (id: string, sid: string, note: string | null) =>
    apiClient.post(`/designs/${id}/deployment/submissions/${sid}/accept`, { note }).then(r => r.data.data),
  /** chunk 3.4: a field test, and its evidence (declared, then uploaded; complete only when the bytes match) */
  recordTest: (id: string, body: { kind: DeploymentItem['kind']; id: string; test_kind: string; result: 'PASS' | 'FAIL';
                                   reading?: Record<string, unknown> | null; note?: string | null }) =>
    apiClient.post<APIResponse<{ id: string }>>(`/designs/${id}/deployment/tests`, body).then(r => r.data.data),
  declareEvidence: (id: string, body: { kind: DeploymentItem['kind']; id: string; filename: string; content_type: string;
                                        size_bytes: number; sha256: string; test_id?: string | null }) =>
    apiClient.post<APIResponse<{ id: string; status: string }>>(`/designs/${id}/deployment/evidence`, body).then(r => r.data.data),
  /** U14: one complete evidence file, for the project's assigned department and people */
  downloadEvidence: (id: string, evidenceId: string) =>
    apiClient.get<Blob>(`/designs/${id}/deployment/evidence/${evidenceId}/content`, { responseType: 'blob' }).then(r => r.data),
  uploadEvidence: (id: string, evidenceId: string, data: ArrayBuffer) =>
    apiClient.put<APIResponse<{ id: string; status: string }>>(`/designs/${id}/deployment/evidence/${evidenceId}/content`, data,
      { headers: { 'Content-Type': 'application/octet-stream' } }).then(r => r.data.data),
  /** chunk 3.3: raise a variation for a submission outside tolerance */
  raiseVariation: (id: string, sid: string, body: { reason: string; cost_impact?: string | null; schedule_impact_days?: number | null }) =>
    apiClient.post(`/designs/${id}/deployment/submissions/${sid}/variation`, body).then(r => r.data.data),
  rejectSubmission: (id: string, sid: string, note: string) =>
    apiClient.post(`/designs/${id}/deployment/submissions/${sid}/reject`, { note }).then(r => r.data.data),

  promote: (id: string, pkg?: string | null) =>
    apiClient.post<APIResponse<PromoteResult>>(`/designs/${id}/promote`, undefined, { params: { package: pkg ?? undefined } }).then(r => r.data.data),
};
