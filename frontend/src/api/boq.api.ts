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
};
