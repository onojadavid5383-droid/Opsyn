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

export function collectionError(error: unknown): string {
  if (typeof error === 'object' && error !== null && 'message' in error && typeof error.message === 'string') return error.message;
  return 'The request could not be completed. Refresh to check its current state before retrying.';
}
