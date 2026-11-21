import apiClient from '../../api/client';

/** IF-4B.26C collector onboarding. Setup codes are credentials: fetched as images only, never cached or stored. */
export type IdentityState = 'PROVISIONING' | 'ACTIVE' | 'REVOKING' | 'REVOKED' | 'FAILED';
export type IdentityOutcome = 'CONFIRMED' | 'ALREADY' | 'UNCERTAIN' | 'REFUSED';
export type CredentialAction = 'PROVISION_REQUESTED' | 'PROVISION' | 'SHOW_QR' | 'SELF_SHOW_QR' | 'SELF_SAVE_QR'
  | 'REVOKE_REQUESTED' | 'REVOKE' | 'REPLACE_REQUESTED';
export interface CollectorIdentity {
  id: string; connection_id: string; user_id: string; username: string; design_id: string;
  central_actor_id: number | null; state: IdentityState; replaces: string | null; created_by: string; created_at: string;
  revoked_by: string | null; revoked_at: string | null; updated_at: string;
  outcome?: IdentityOutcome | null; reason?: string | null; reused?: boolean;
}
export interface OwnIdentity extends CollectorIdentity { profile_id: string }
export interface CredentialEvent {
  id: string; identity_id: string; actor_user_id: string; action: CredentialAction;
  outcome: 'RECORDED' | IdentityOutcome; created_at: string;
}
export interface IdentityPage { success: boolean; data: CollectorIdentity[]; has_more: boolean; next_cursor: string | null }
export interface ReplaceResult { previous: CollectorIdentity; replacement: CollectorIdentity; reissue: string[]; reused: boolean }
export interface IdentityRequest { idempotency_key: string; design_id: string; connection_id: string; user_id: string }
interface Result<T> { success: boolean; data: T }

const root = '/field-collection';
const one = (id: string) => `${root}/collector-identities/${encodeURIComponent(id)}`;
// Belt and braces with the server's no-store: ask every cache between us and the API not to keep the image.
const image = { responseType: 'blob' as const, headers: { 'Cache-Control': 'no-store', Pragma: 'no-cache' } };

export const onboardingApi = {
  list: async (design: string, connection: string, after?: string) =>
    (await apiClient.get<IdentityPage>(`${root}/collector-identities`, { params: { design_id: design, connection_id: connection, after } })).data,
  request: async (body: IdentityRequest) => (await apiClient.post<Result<CollectorIdentity>>(`${root}/collector-identities`, body)).data.data,
  apply: async (id: string) => (await apiClient.post<Result<CollectorIdentity>>(`${one(id)}/apply`)).data.data,
  revoke: async (id: string) => (await apiClient.post<Result<CollectorIdentity>>(`${one(id)}/revoke`)).data.data,
  replace: async (id: string, body: { idempotency_key: string }) =>
    (await apiClient.post<Result<ReplaceResult>>(`${one(id)}/replace`, body)).data.data,
  events: async (id: string) => (await apiClient.get<Result<CredentialEvent[]>>(`${one(id)}/events`)).data.data,
  setupCode: async (id: string) => (await apiClient.get<Blob>(`${one(id)}/setup-qr`, image)).data,
  mine: async () => (await apiClient.get<Result<OwnIdentity[]>>(`${root}/me/collector-identities`)).data.data,
  mySetupCode: async (connection: string, save = false) =>
    (await apiClient.get<Blob>(`${root}/me/setup-qr`, { ...image, params: { connection_id: connection, save } })).data,
};
