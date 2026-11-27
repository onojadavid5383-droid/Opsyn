import apiClient from '../../api/client';

export type CollectionAction = 'capture' | 'forward' | 'review';
export interface CollectionWork {
  id: string;
  connection_id: string;
  design_id: string;
  target_id: string;
  form_id: string;
  form_version: string;
  assigned_user_id: string;
  reviewer_user_id: string;
  active: boolean;
  design_name: string;
  target_code: string;
  transfer_active: boolean;
  intake_configured: boolean;
  available_actions: CollectionAction[];
}
export interface CollectionReceipt {
  id: string;
  instance_id: string;
  revision_id: string;
  created_at: string;
  status: string;
  issues: unknown[];
  submission_id: string | null;
  review_status: string | null;
}
export interface ReceiptMedia { observation_id: string; name: string; bytes: number; content_sha256: string }
interface Point { type: 'Point'; coordinates: number[] }
export interface CollectionReceiptDetail extends CollectionReceipt {
  expected_media: string[];
  current_position: Point | null;
  reported_position: Point | null;
  /** Set when the form named an earlier assignment this one replaced (App User reissue). */
  previous_assignment?: string | null;
  media: ReceiptMedia[];
}
export interface CollectionPage<T> { success: boolean; data: T[]; has_more: boolean }
export interface CollectionProfile { profile_id: string; label: string; base_url: string; project_id: number }
export interface CollectionConnection {
  id: string; profile_id: string; base_url: string; project_id: number; active: boolean; created_at: string;
}
export type DiscoveryState = 'READY' | 'RUNNING' | 'RETRY' | 'PAUSED' | 'SUCCEEDED' | 'CANCELLED' | 'EXPIRED';
export interface DiscoveryJob {
  id: string; work_item_id: string; state: DiscoveryState; revision: number;
  claims: number; steps: number; failures: number; code: string | null;
  next_attempt_at: string; expires_at: string; created_at: string; updated_at: string; reused: boolean;
  events?: { revision: number; action: string; state: DiscoveryState; code: string | null; recorded_at: string }[];
}
export interface PublicationPolicy {
  policy_id: string; connection_id: string; schema_version_id: string; allowed_field_keys: string[];
  form_name: string | null; form_version: number | null; source_published: boolean;
  transfer_active: boolean; approved_connection: boolean; connection_label: string | null;
}
export interface CollectionPublication {
  id: string; policy_id?: string; connection_id: string; schema_version_id: string;
  form_id: string; form_version: string; prepared_at: string; confirmed_at: string | null;
  status: 'PREPARED' | 'CONFIRMED'; reused?: boolean;
}
export interface CollectionBrief {
  id: string; work_item_id: string; issued_at: string; packet_sha256: string; reused: boolean;
  packet: {
    format: 'opsyn.collection-assignment.v1'; entry_method: 'manual'; work_item_id: string;
    form: { id: string; version: string; title: string | null; xml_sha256: string };
    entry_values: Record<string, string>;
    capture: { position_field: string; max_accuracy_m: number };
  };
}
interface Result<T> { success: boolean; data: T }
const root = '/field-collection';
const workPath = (id: string) => `${root}/work-items/${encodeURIComponent(id)}`;

export const collectionConnectionsApi = {
  profiles: async () => (await apiClient.get<Result<CollectionProfile[]>>(`${root}/profiles`)).data.data,
  list: async (after?: string) => (await apiClient.get<CollectionPage<CollectionConnection>>(`${root}/connections`, { params: { after } })).data,
  create: async (profileId: string) => (await apiClient.post<Result<CollectionConnection & { reused: boolean }>>(`${root}/connections`, { profile_id: profileId })).data.data,
  transfer: async (id: string, active: boolean) => (await apiClient.patch<Result<CollectionConnection>>(`${root}/connections/${encodeURIComponent(id)}`, { active })).data.data,
};

const jobPath = (work: string, job?: string) => `${workPath(work)}/discovery-jobs${job ? `/${encodeURIComponent(job)}` : ''}`;
export const collectionDiscoveryApi = {
  list: async (work: string, after?: string) => (await apiClient.get<CollectionPage<DiscoveryJob>>(jobPath(work), { params: { after } })).data,
  status: async (work: string, job: string) => (await apiClient.get<Result<DiscoveryJob>>(jobPath(work, job))).data.data,
  create: async (work: string, key: string) => (await apiClient.post<Result<DiscoveryJob>>(jobPath(work), { idempotency_key: key })).data.data,
  cancel: async (work: string, job: string) => (await apiClient.post<Result<DiscoveryJob>>(`${jobPath(work, job)}/cancel`, {})).data.data,
  runStep: async (work: string, job: string): Promise<DiscoveryJob> => {
    // The claim must commit before source I/O. Its token stays in this call only.
    const claimed = (await apiClient.post<Result<DiscoveryJob & { lease: { token: string; until: string } | null }>>(`${jobPath(work, job)}/claim`, {})).data.data;
    const { lease, ...current } = claimed;
    if (!lease) return current;
    return (await apiClient.post<Result<DiscoveryJob>>(`${jobPath(work, job)}/step`, { lease_token: lease.token })).data.data;
  },
};

export const collectionPublicationsApi = {
  policies: async (after?: string) => (await apiClient.get<CollectionPage<PublicationPolicy>>(`${root}/publication-policies`, { params: { after } })).data,
  list: async (after?: string) => (await apiClient.get<CollectionPage<CollectionPublication>>(`${root}/publications`, { params: { after } })).data,
  status: async (id: string) => (await apiClient.get<Result<CollectionPublication>>(`${root}/publications/${encodeURIComponent(id)}`)).data.data,
  prepare: async (policy: string, key: string) => (await apiClient.post<Result<CollectionPublication>>(`${root}/publications`, { policy_id: policy, idempotency_key: key })).data.data,
  publish: async (id: string) => (await apiClient.post<Result<CollectionPublication>>(`${root}/publications/${encodeURIComponent(id)}/publish`, {})).data.data,
};

export const collectionApi = {
  delivery: async (id: string, key: string) => (await apiClient.post<Result<CollectionBrief>>(
    `${workPath(id)}/deliveries`, { idempotency_key: key })).data.data,
  list: async (after?: string) => (await apiClient.get<CollectionPage<CollectionWork>>(`${root}/work-items`, { params: { after } })).data,
  work: async (id: string) => (await apiClient.get<Result<CollectionWork>>(workPath(id))).data.data,
  receipts: async (id: string, after?: string) => (await apiClient.get<CollectionPage<CollectionReceipt>>(`${workPath(id)}/receipts`, { params: { after } })).data,
  receipt: async (id: string, receipt: string) => (await apiClient.get<Result<CollectionReceiptDetail>>(`${workPath(id)}/receipts/${encodeURIComponent(receipt)}`)).data.data,
  media: async (id: string, receipt: string, media: ReceiptMedia) => (await apiClient.get<Blob>(
    `${workPath(id)}/receipts/${encodeURIComponent(receipt)}/media/${encodeURIComponent(media.observation_id)}/${encodeURIComponent(media.name)}`,
    { responseType: 'blob' })).data,
  capture: async (id: string, instanceId: string) => {
    await apiClient.post(`${workPath(id)}/capture`, { instance_id: instanceId });
  },
  forward: async (id: string, receipt: string) => {
    await apiClient.post(`${workPath(id)}/receipts/${encodeURIComponent(receipt)}/forward`, {});
  },
  review: async (id: string, receipt: string, decision: 'ACCEPT' | 'REJECT', note: string) => {
    await apiClient.post(`${workPath(id)}/receipts/${encodeURIComponent(receipt)}/review`, { decision, note: note.trim() || null });
  },
};

// ── As-built capture forms (field collection phase 2) ──
export type CaptureSource = 'csv' | 'entities';
export interface CaptureFormPreview {
  package_id: string; package_number: string; source: CaptureSource; form_id: string; version: string; title: string;
  items: number; unnamed_items: number; dataset: string | null; attachments: string[]; warning: string | null;
}
export interface CaptureFormPublished {
  connection_id: string; source: CaptureSource; form_id: string; version: string; items: number;
  published_by: string | null; published_at: string;
}
export interface CaptureFormReceipt {
  package_id: string; form_id: string; version: string; source: CaptureSource; reused: boolean; items: number;
  entities: { created: number; updated: number; unchanged: number } | null;
}
const packagePath = (id: string) => `${root}/packages/${encodeURIComponent(id)}`;
export const captureFormsApi = {
  preview: async (pkg: string, source: CaptureSource) =>
    (await apiClient.get<Result<CaptureFormPreview>>(`${packagePath(pkg)}/capture-form`, { params: { source } })).data.data,
  published: async (pkg: string) => (await apiClient.get<Result<CaptureFormPublished[]>>(`${packagePath(pkg)}/capture-forms`)).data.data,
  publish: async (pkg: string, connectionId: string, source: CaptureSource) =>
    (await apiClient.post<Result<CaptureFormReceipt>>(`${packagePath(pkg)}/capture-forms`, { connection_id: connectionId, source })).data.data,
};

// ── Package assignments (field collection phase 3) ──
export interface PackageAssignment {
  id: string; package_id: string; team_id: string | null; team_name: string | null; user_id: string | null;
  user_name: string | null; assigned_by: string | null; assigned_at: string; ended_at: string | null;
  end_reason: string | null; grace_until: string | null;
}
export interface AccessOutcome { synced?: { form_id: string; granted: number; revoked: number; without_app_user: number }[]; error?: string }
export interface MyPackage {
  package_id: string; package_number: string; label: string | null; design_id: string; design_name: string;
  project_id: string; project_name: string; standing: 'ASSIGNED' | 'GRACE'; grace_until: string | null;
  items: number; captured: number;
}
export const packageAssignmentsApi = {
  list: async (pkg: string) => (await apiClient.get<Result<PackageAssignment[]>>(`${packagePath(pkg)}/assignments`)).data.data,
  assign: async (pkg: string, holder: { team_id: string } | { user_id: string }) =>
    (await apiClient.post<Result<PackageAssignment & { reused: boolean; access: AccessOutcome }>>(`${packagePath(pkg)}/assignments`, holder)).data.data,
  end: async (id: string, reason: string) =>
    (await apiClient.post<Result<PackageAssignment & { access: AccessOutcome }>>(`${root}/package-assignments/${encodeURIComponent(id)}/end`, { reason })).data.data,
  mine: async () => (await apiClient.get<Result<MyPackage[]>>(`${root}/me/packages`)).data.data,
};

export function collectionError(error: unknown): string {
  if (typeof error === 'object' && error !== null && 'message' in error && typeof error.message === 'string') return error.message;
  return 'The request could not be completed. Refresh to check its current state before retrying.';
}

// ── As-built capture review (field collection phase 5) ──
interface GeoPoint { type: 'Point'; coordinates: number[] }
export interface CaptureFlag { code: string; message: string; submission_id?: string }
export interface CaptureMove { original: GeoPoint; moved: GeoPoint; reason: string; moved_by: string | null; moved_at: string }
export interface ReviewCapture {
  id: string; item_id: string | null; code: string | null; field_id: string | null; type: string | null; street: string | null;
  capture_status: 'INSTALLED' | 'ADJUSTED' | 'ADDED' | 'NOT_INSTALLED'; review_status: 'SUBMITTED' | 'ACCEPTED' | 'REJECTED' | 'SUPERSEDED';
  measure: { measure: string; value?: number; limit?: number }; flags: CaptureFlag[]; collector: string | null;
  submitted_by: string | null; captured_at: string | null; submitted_at: string; reroute_approved: boolean;
  designed: GeoPoint | null; captured: GeoPoint | null; moved: GeoPoint | null; moves: CaptureMove[];
  linked_box_id: string | null; recapture_reason: string | null; review_note: string | null; package_id: string;
}
export interface CaptureQueue { captures: ReviewCapture[]; conflicts: { item_id: string; captures: string[] }[]; waiting: number }
const capturePath = (design: string) => `/designs/${encodeURIComponent(design)}/deployment/captures`;
export const captureReviewApi = {
  queue: async (design: string, pkg?: string) =>
    (await apiClient.get<Result<CaptureQueue>>(capturePath(design), { params: { package: pkg } })).data.data,
  decide: async (design: string, id: string, action: 'accept' | 'reject' | 'pick', note: string) =>
    (await apiClient.post(`${capturePath(design)}/${encodeURIComponent(id)}/${action}`, { note: note.trim() || null })).data,
  move: async (design: string, id: string, coordinates: [number, number], reason: string) =>
    (await apiClient.post(`${capturePath(design)}/${encodeURIComponent(id)}/move`,
      { geometry: { type: 'Point', coordinates }, reason: reason.trim() })).data,
  reroute: async (design: string, id: string, approved: boolean) =>
    (await apiClient.post(`${capturePath(design)}/${encodeURIComponent(id)}/reroute`, { approved })).data,
};
export interface IntakeResult { recorded: number; already: number; refused: { instance_id: string; reason: string }[] }
export const captureIntakeApi = {
  pull: async (pkg: string) => (await apiClient.post<Result<IntakeResult>>(`${root}/packages/${encodeURIComponent(pkg)}/capture-intake`, {})).data.data,
};

// ── As-built approval (field collection phase 7) ──
export interface AsBuiltApproval {
  id: string; kind: 'design' | 'boq'; revision: number; status: 'PENDING' | 'APPROVED' | 'REJECTED' | 'WITHDRAWN' | 'REVOKED';
  submitted_by: string | null; submitted_at: string; decided_at: string | null; revoked_at: string | null;
  revoke_reason: string | null; revoked_by: string | null;
  applied: { moved: number; placed: string[]; rerouted: unknown[] } | null;
}
const approvalPath = (design: string) => `/designs/${encodeURIComponent(design)}/deployment`;
export const asBuiltApprovalApi = {
  history: async (design: string, pkg: string) =>
    (await apiClient.get<Result<AsBuiltApproval[]>>(`${approvalPath(design)}/asbuilt-approvals`, { params: { package: pkg } })).data.data,
  submit: async (design: string, pkg: string, note: string) =>
    (await apiClient.post(`${approvalPath(design)}/asbuilt-approvals`, { note: note.trim() || null }, { params: { package: pkg } })).data,
  decide: async (requestId: string, decision: 'APPROVE' | 'REJECT', comment: string) =>
    (await apiClient.post(`/approvals/${encodeURIComponent(requestId)}/decide`, { decision, comment: comment.trim() || null })).data,
  revoke: async (design: string, requestId: string, reason: string) =>
    (await apiClient.post(`${approvalPath(design)}/asbuilt-approvals/${encodeURIComponent(requestId)}/revoke`, { reason: reason.trim() })).data,
  resubmitBoq: async (design: string, pkg: string, note: string) =>
    (await apiClient.post(`${approvalPath(design)}/asbuilt-boq`, { note: note.trim() || null }, { params: { package: pkg } })).data,
};

// ── As-built BOQ comparison (field collection phase 8) ──
export interface BoqComparisonLine { key: string; group: string; item: string; code: string; unit: string; fiber_count: number | null;
  proposed: number; as_built: number; difference: number }
export interface BoqComparison {
  package_id: string; package_number: string; lines: BoqComparisonLine[];
  not_installed: { code: string; type: string; street: string | null }[];
  added: { code: string; design_code: string; type: string; street: string | null }[];
  streets: { street: string | null; type: string; proposed: number; as_built: number; borrowed: number; difference: number }[];
  cables: { code: string; category: string; fiber_count: number | null; proposed_m: number | null; as_built_m: number | null; why: string }[];
}
export const asBuiltBoqApi = {
  comparison: async (design: string, pkg: string) =>
    (await apiClient.get<Result<BoqComparison | null>>(`/designs/${encodeURIComponent(design)}/deployment/asbuilt-boq`, { params: { package: pkg } })).data.data,
};

// ── Field progress (field collection phase 10) ──
export interface ProgressCounts { proposed: number; captured: number; not_installed: number; added: number; waiting: number }
export interface ProgressPackage { package_id: string; package_number: string; label: string | null; design_id: string;
  design_name: string; totals: ProgressCounts; streets: (ProgressCounts & { street: string | null })[] }
export interface FieldProgress { scope: 'all' | 'teams';
  projects: { project_id: string; project_name: string; totals: ProgressCounts; packages: ProgressPackage[] }[] }
export const fieldProgressApi = {
  get: async () => (await apiClient.get<Result<FieldProgress>>(`${root}/progress`)).data.data,
};
