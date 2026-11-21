import apiClient from '../../api/client';

export interface AssignmentChoicePage<T> {
  success: boolean; data: T[]; has_more: boolean; next_cursor: string | null;
}
/** Central App User from the approved connection's directory; numeric cursor (IF-4B.25A). */
export interface AssignmentCollector { id: number; display_name: string; active: boolean }
export interface CollectorChoicePage {
  success: boolean; data: AssignmentCollector[]; has_more: boolean; next_cursor: number | null;
}
export interface AssignmentDesign { id: string; name: string }
export interface AssignmentConnection { id: string; label: string; transfer_active: boolean }
export interface AssignmentTarget { id: string; asset_code: string; asset_type: string; deployment_id: string; package_number: string }
export interface AssignmentStaff { id: string; username: string; can_capture: boolean; can_review: boolean }
export interface AssignmentForm {
  id: string; form_id: string; form_version: string; title: string; transfer_active: boolean;
  fields: { key: string; label: string; type: 'coordinates' | 'string' | 'text'; required: boolean }[];
}
export interface IssueCollectionAssignment {
  idempotency_key: string; connection_id: string; design_id: string; target_id: string; schema_version_id: string;
  assigned_user_id: string; reviewer_user_id: string; central_actor_id: number; max_accuracy_m: number;
  position_field: string; code_field: string; reference_field: string;
}
export interface IssuedCollectionAssignment {
  id: string; connection_id: string; design_id: string; target_id: string; form_id: string; form_version: string;
  assigned_user_id: string; reviewer_user_id: string; active: boolean; reused?: boolean;
}
export interface CollectionAssignmentRecord extends IssuedCollectionAssignment {
  issued_at: string; design_name: string; target_code: string; package_number: string; package_status: string;
  transfer_active: boolean; collector_name: string; reviewer_name: string; target_changed: boolean; can_open_work: boolean;
}
/** IF-4B.26: audited grant/revoke of the assigned App User's access to the exact form. */
export type FormAccessAction = 'GRANT' | 'REVOKE';
export type FormAccessOutcome = 'PENDING' | 'CONFIRMED' | 'ALREADY' | 'UNCERTAIN' | 'REFUSED';
export interface FormAccessRecord {
  id: string; work_item_id: string; connection_id: string; form_id: string; form_version: string;
  central_actor_id: number; action: FormAccessAction; outcome: FormAccessOutcome; requested_by: string;
  created_at: string; resolved_at: string | null; reason?: string | null; reused?: boolean;
}
interface Result<T> { success: boolean; data: T }
const root = '/field-collection';
const options = `${root}/issuance-options`;

export const collectionAssignmentsApi = {
  issued: async (after?: string) => (await apiClient.get<AssignmentChoicePage<CollectionAssignmentRecord>>(`${root}/issued-assignments`, { params: { after } })).data,
  assignment: async (id: string) => (await apiClient.get<Result<CollectionAssignmentRecord>>(`${root}/issued-assignments/${encodeURIComponent(id)}`)).data.data,
  designs: async (after?: string) => (await apiClient.get<AssignmentChoicePage<AssignmentDesign>>(`${options}/designs`, { params: { after } })).data,
  connections: async (design: string, after?: string) => (await apiClient.get<AssignmentChoicePage<AssignmentConnection>>(`${options}/connections`, { params: { design_id: design, after } })).data,
  targets: async (design: string, after?: string) => (await apiClient.get<AssignmentChoicePage<AssignmentTarget>>(`${options}/targets`, { params: { design_id: design, after } })).data,
  staff: async (design: string, after?: string) => (await apiClient.get<AssignmentChoicePage<AssignmentStaff>>(`${options}/staff`, { params: { design_id: design, after } })).data,
  forms: async (design: string, connection: string, after?: string) => (await apiClient.get<AssignmentChoicePage<AssignmentForm>>(`${options}/publications`, { params: { design_id: design, connection_id: connection, after } })).data,
  collectors: async (design: string, connection: string, after?: number) => (await apiClient.get<CollectorChoicePage>(`${options}/collectors`, { params: { design_id: design, connection_id: connection, after } })).data,
  issue: async (body: IssueCollectionAssignment) => (await apiClient.post<Result<IssuedCollectionAssignment>>(`${root}/work-items`, body)).data.data,
  accessHistory: async (work: string) => (await apiClient.get<Result<FormAccessRecord[]>>(`${root}/issued-assignments/${encodeURIComponent(work)}/form-access`)).data.data,
  requestAccess: async (work: string, body: { idempotency_key: string; action: FormAccessAction }) =>
    (await apiClient.post<Result<FormAccessRecord>>(`${root}/issued-assignments/${encodeURIComponent(work)}/form-access`, body)).data.data,
  applyAccess: async (work: string, access: string) =>
    (await apiClient.post<Result<FormAccessRecord>>(`${root}/issued-assignments/${encodeURIComponent(work)}/form-access/${encodeURIComponent(access)}/apply`)).data.data,
};
