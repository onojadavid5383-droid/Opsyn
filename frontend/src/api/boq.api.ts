// ============================================================
// OPSYN — BOQ Manager API (chunk 2.5). Backend: app/modules/approval/router.py (/boqs)
// ============================================================

import type { APIResponse, BoqDetail, BoqListRow } from '@shared';
import apiClient from './client';

export const boqApi = {
  list: (params: { status?: string; q?: string; projectId?: string }) =>
    apiClient.get<APIResponse<BoqListRow[]>>('/boqs', {
      params: { status: params.status || undefined, q: params.q || undefined, project_id: params.projectId || undefined },
    }).then(r => r.data.data),
  get: (requestId: string) => apiClient.get<APIResponse<BoqDetail>>(`/boqs/${requestId}`).then(r => r.data.data),
  /** chunk 2.7: the BOQ as a PDF (tenant-branded, byte-identical on every download) */
  pdf: (requestId: string) => apiClient.get<Blob>(`/boqs/${requestId}/pdf`, { responseType: 'blob' }).then(r => r.data),
};
