// ============================================================
// OPSYN — product catalogue API (chunk 2.3). Backend: app/modules/catalogue/router.py
// ============================================================

import type {
  APIResponse, CatalogueFeatureTypes, CatalogueLengthClass, CatalogueMapping, CatalogueProduct, CatalogueTemplate,
  CatalogueTemplateSummary,
} from '@shared';
import apiClient from './client';

const d = <T,>(p: Promise<{ data: APIResponse<T> }>) => p.then(r => r.data.data);

export const catalogueApi = {
  access: () => d<{ can_manage: boolean; can_delete: boolean }>(apiClient.get('/catalogue/access')),
  featureTypes: () => d<CatalogueFeatureTypes>(apiClient.get('/catalogue/feature-types')),

  products: (params: { q?: string; includeInactive?: boolean; category?: string }) =>
    d<CatalogueProduct[]>(apiClient.get('/catalogue/products', {
      params: { q: params.q || undefined, category: params.category || undefined,
                include_inactive: params.includeInactive || undefined },
    })),
  createProduct: (body: Partial<CatalogueProduct>) => d<CatalogueProduct>(apiClient.post('/catalogue/products', body)),
  deleteProduct: (id: string) => d<{ deleted: string }>(apiClient.delete(`/catalogue/products/${id}`)),
  updateProduct: (id: string, body: Partial<CatalogueProduct>) =>
    d<CatalogueProduct>(apiClient.patch(`/catalogue/products/${id}`, body)),

  templates: (includeInactive = false) =>
    d<CatalogueTemplateSummary[]>(apiClient.get('/catalogue/templates', { params: { include_inactive: includeInactive || undefined } })),
  template: (id: string) => d<CatalogueTemplate>(apiClient.get(`/catalogue/templates/${id}`)),
  createTemplate: (body: Record<string, unknown>) => d<CatalogueTemplate>(apiClient.post('/catalogue/templates', body)),
  updateTemplate: (id: string, body: Record<string, unknown>) =>
    d<CatalogueTemplate>(apiClient.patch(`/catalogue/templates/${id}`, body)),

  mappings: () => d<CatalogueMapping[]>(apiClient.get('/catalogue/mappings')),
  createMapping: (body: Record<string, unknown>) => d<CatalogueMapping>(apiClient.post('/catalogue/mappings', body)),
  deleteMapping: (id: string) => d<{ deleted: string }>(apiClient.delete(`/catalogue/mappings/${id}`)),

  lengthClasses: () => d<CatalogueLengthClass[]>(apiClient.get('/catalogue/length-classes')),
  createLengthClass: (body: Record<string, unknown>) =>
    d<CatalogueLengthClass>(apiClient.post('/catalogue/length-classes', body)),
  deleteLengthClass: (id: string) => d<{ deleted: string }>(apiClient.delete(`/catalogue/length-classes/${id}`)),

  // Import keywords per structure layer (chunk C.7, DC-32). Backend: app/modules/design/import_keywords.py
  importKeywords: () => d<ImportKeywordSetting[]>(apiClient.get('/design-import-keywords')),
  saveImportKeywords: (layer: string, body: ImportKeywordBody) =>
    d<ImportKeywordSetting>(apiClient.put(`/design-import-keywords/${layer}`, body)),
  removeImportKeywords: (layer: string) => d<{ removed: boolean }>(apiClient.delete(`/design-import-keywords/${layer}`)),
};

export interface ImportKeywordBody {
  attribute: string;
  new_keywords: string[];
  existing_keywords: string[];
  code_attribute: string;
}

export interface ImportKeywordSetting {
  layer_key: 'pole' | 'handhole' | 'manhole';
  label: string;
  attribute: string | null;
  new_keywords: string[];
  existing_keywords: string[];
  code_attribute: string | null;
  updated_at: string | null;
  updated_by: string | null;
}
