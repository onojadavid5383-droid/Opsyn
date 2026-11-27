// ============================================================
// OPSYN NETWORK MAP — server state (TanStack Query).
//
// Keys:
//   ['network','layers']        registry + counts + revision (tile URL)
//   ['network','bounds']        live extent, for "fit to network"
//   ['network','asset', id]     one asset, authoritative detail
//   ['network','search', …]     search results
//
//   ['network','catalogue']     types + attribute specs (static per deploy)
//   ['network','cable', id]     one cable
//   ['network','register', …]   the Infrastructure register pages
//
// A write to the live network (lifecycle change, edit, sync) moves the
// revision, so it invalidates layers (new tile URL → fresh tiles), bounds,
// the register pages and the one object it touched — never the whole cache.
// ============================================================

import { useMutation, useQuery, useQueryClient, keepPreviousData } from '@tanstack/react-query';
import type { NetAssetType, NetChangeSetStatus, NetFibreStatus, NetTraceDirection } from '@shared';
import { networkApi, type NetAssetPatch, type NetCablePatch, type NetworkSearchField } from '../../api/network.api';

export const networkKeys = {
  all:       ['network'] as const,
  layers:    ['network', 'layers'] as const,
  bounds:    ['network', 'bounds'] as const,
  catalogue: ['network', 'catalogue'] as const,
  asset:     (id: string) => ['network', 'asset', id] as const,
  cable:     (id: string) => ['network', 'cable', id] as const,
  search:    (q: string, field: NetworkSearchField, type?: NetAssetType) => ['network', 'search', q, field, type ?? ''] as const,
  assetPage: (p: object) => ['network', 'register', 'assets', p] as const,
  cablePage: (p: object) => ['network', 'register', 'cables', p] as const,
};

/** Types, attribute specs and vocabularies — changes only with a deploy */
export function useCatalogue() {
  return useQuery({ queryKey: networkKeys.catalogue, queryFn: networkApi.catalogue, staleTime: Infinity, gcTime: Infinity });
}

export function useCable(id: string | null) {
  return useQuery({
    queryKey: networkKeys.cable(id ?? ''),
    queryFn: () => networkApi.getCable(id!),
    enabled: !!id,
    staleTime: 30_000,
  });
}

export function useUpdateCable(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (patch: NetCablePatch) => networkApi.updateCable(id, patch),
    onSuccess: cable => {
      qc.setQueryData(networkKeys.cable(id), cable);
      qc.invalidateQueries({ queryKey: networkKeys.layers });
      qc.invalidateQueries({ queryKey: ['network', 'register'] });
      qc.invalidateQueries({ queryKey: ['network', 'timeline', 'cable', id] });
    },
  });
}

export function useAssetPage(params: Parameters<typeof networkApi.list>[0] & { page: number; size: number }) {
  return useQuery({
    queryKey: networkKeys.assetPage(params),
    queryFn: () => networkApi.list(params),
    placeholderData: keepPreviousData,
  });
}

export function useCablePage(params: { category?: string; status?: string; q?: string; page: number; size: number }, enabled = true) {
  return useQuery({
    queryKey: networkKeys.cablePage(params),
    queryFn: () => networkApi.cables(params),
    enabled,
    placeholderData: keepPreviousData,
  });
}

export function useLayerRegistry() {
  return useQuery({ queryKey: networkKeys.layers, queryFn: networkApi.layers, staleTime: 60_000 });
}

export function useNetworkBounds() {
  return useQuery({ queryKey: networkKeys.bounds, queryFn: networkApi.bounds, staleTime: 60_000 });
}

export function useAsset(id: string | null) {
  return useQuery({
    queryKey: networkKeys.asset(id ?? ''),
    queryFn: () => networkApi.get(id!),
    enabled: !!id,
    staleTime: 30_000,
  });
}

export function useAssetSearch(q: string, field: NetworkSearchField, type?: NetAssetType) {
  const term = q.trim();
  return useQuery({
    queryKey: networkKeys.search(term, field, type),
    queryFn: () => networkApi.search(term, field, type),
    enabled: term.length >= 2,
    staleTime: 15_000,
    placeholderData: keepPreviousData,
  });
}

export function useUpdateAsset(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (patch: NetAssetPatch) => networkApi.update(id, patch),
    onSuccess: asset => {
      qc.setQueryData(networkKeys.asset(id), asset);
      qc.invalidateQueries({ queryKey: networkKeys.layers });
      qc.invalidateQueries({ queryKey: networkKeys.bounds });
      qc.invalidateQueries({ queryKey: ['network', 'search'] });
      qc.invalidateQueries({ queryKey: ['network', 'register'] });
      qc.invalidateQueries({ queryKey: ['network', 'timeline', 'asset', id] });
    },
  });
}

// ── Containment and support (chunk 5.2) ──────────────────────
//   ['network','support', assetId]   mounted on / carries / ducts ending here
//   ['network','cable-ducts', id]     the ducts a cable runs through
//   ['network','duct', id]            one duct and the cables in it
// Recording a mounting or a cable's ducts changes the other side too (the pole's list, the duct's cables), and adds
// an audit entry (the timeline and history): all of those are refetched.

export function useAssetSupport(id: string | null) {
  return useQuery({ queryKey: ['network', 'support', id ?? ''], queryFn: () => networkApi.assetSupport(id!), enabled: !!id });
}

export function useCableDucts(id: string | null) {
  return useQuery({ queryKey: ['network', 'cable-ducts', id ?? ''], queryFn: () => networkApi.cableDucts(id!), enabled: !!id });
}

export function useDuct(id: string | null) {
  return useQuery({ queryKey: ['network', 'duct', id ?? ''], queryFn: () => networkApi.getDuct(id!), enabled: !!id, staleTime: 30_000 });
}

function useContainmentRefresh() {
  const qc = useQueryClient();
  return () => {
    for (const k of ['support', 'cable-ducts', 'duct', 'timeline', 'register']) qc.invalidateQueries({ queryKey: ['network', k] });
    qc.invalidateQueries({ queryKey: networkKeys.layers });
    qc.invalidateQueries({ queryKey: ['history'] });                       // the raw audit trail (designQueries)
  };
}

export function useSetMount(id: string) {
  const refresh = useContainmentRefresh();
  return useMutation({ mutationFn: (hostId: string | null) => networkApi.setMount(id, hostId), onSuccess: refresh });
}

export function useSetCableDucts(id: string) {
  const refresh = useContainmentRefresh();
  return useMutation({
    mutationFn: (ducts: { duct_id: string; subduct: number | null }[]) => networkApi.setCableDucts(id, ducts),
    onSuccess: refresh,
  });
}

// ── Fibre and port paths (chunk 5.3) ─────────────────────────
//   ['network','ports', assetId]   ['network','splices', assetId]   ['network','path', portId]
// A termination or a splice changes paths through other devices too: all paths are refetched.

export function usePorts(assetId: string | null) {
  return useQuery({ queryKey: ['network', 'ports', assetId ?? ''], queryFn: () => networkApi.ports(assetId!), enabled: !!assetId });
}

export function useSplices(assetId: string | null) {
  return useQuery({ queryKey: ['network', 'splices', assetId ?? ''], queryFn: () => networkApi.splices(assetId!), enabled: !!assetId });
}

export function usePortPath(portId: string | null, direction?: import('@shared').NetPortTraceDirection) {
  return useQuery({
    queryKey: ['network', 'path', portId ?? '', direction],
    queryFn: () => direction ? networkApi.portPath(portId!, direction) : networkApi.portPath(portId!),
    enabled: !!portId,
  });
}

export function useCorePath(cableId: string, fiberNo: number, direction: import('@shared').NetPortTraceDirection) {
  return useQuery({
    queryKey: ['network', 'path', 'core', cableId, fiberNo, direction],
    queryFn: () => networkApi.corePath(cableId, fiberNo, direction),
  });
}

function usePathRefresh() {
  const qc = useQueryClient();
  return () => {
    for (const k of ['ports', 'splices', 'path', 'fibres', 'capacity', 'timeline', 'register']) qc.invalidateQueries({ queryKey: ['network', k] });
    qc.invalidateQueries({ queryKey: ['history'] });
  };
}

export function useSetPortFibre() {
  const refresh = usePathRefresh();
  return useMutation({
    mutationFn: (v: { portId: string; cableId: string | null; fiberNo: number | null }) => networkApi.setPortFibre(v.portId, v.cableId, v.fiberNo),
    onSuccess: refresh,
  });
}

export function useSetPortPatch() {
  const refresh = usePathRefresh();
  return useMutation({
    mutationFn: ({ portId, peerPortId }: { portId: string; peerPortId: string | null }) => networkApi.setPortPatch(portId, peerPortId),
    onSuccess: refresh,
  });
}

export function useAddSplice(assetId: string) {
  const refresh = usePathRefresh();
  return useMutation({ mutationFn: (body: Parameters<typeof networkApi.addSplice>[1]) => networkApi.addSplice(assetId, body), onSuccess: refresh });
}

export function useUpdateSplice() {
  const refresh = usePathRefresh();
  return useMutation({
    mutationFn: ({ id, loss_db, note }: { id: string; loss_db: number | null; note: string | null }) =>
      networkApi.updateSplice(id, { loss_db, note }),
    onSuccess: refresh,
  });
}

export function useAddSpliceTray(assetId: string) {
  const qc = useQueryClient();
  const refresh = usePathRefresh();
  return useMutation({
    mutationFn: (body: Parameters<typeof networkApi.addSpliceTray>[1]) => networkApi.addSpliceTray(assetId, body),
    onSuccess: () => {
      refresh();
      void qc.invalidateQueries({ queryKey: ['network', 'connection-preview'] });
    },
  });
}

export function useRemoveSplice() {
  const refresh = usePathRefresh();
  return useMutation({ mutationFn: (id: string) => networkApi.removeSplice(id), onSuccess: refresh });
}

// ── Capacity measures and reservations (chunk 5.4) ───────────
//   ['network','capacity', kind, id]   ['network','claims', 'asset'|'cable', id]
// A claim or an observation changes the measures, the claims, the timeline and the history.

export function useCapacity(kind: 'asset' | 'cable', id: string | null) {
  return useQuery({ queryKey: ['network', 'capacity', kind, id ?? ''], queryFn: () => networkApi.capacity(kind, id!), enabled: !!id });
}

export function useClaims(kind: 'asset' | 'cable', id: string | null) {
  return useQuery({
    queryKey: ['network', 'claims', kind, id ?? ''],
    queryFn: () => (kind === 'asset' ? networkApi.portClaims(id!) : networkApi.fibreClaims(id!)),
    enabled: !!id,
  });
}

function useCapacityRefresh() {
  const qc = useQueryClient();
  return () => {
    for (const k of ['capacity', 'claims', 'ports', 'timeline']) qc.invalidateQueries({ queryKey: ['network', k] });
    qc.invalidateQueries({ queryKey: ['history'] });
  };
}

export function useClaim() {
  const refresh = useCapacityRefresh();
  return useMutation({ mutationFn: (body: Parameters<typeof networkApi.claim>[0]) => networkApi.claim(body), onSuccess: refresh });
}

export function useReleaseClaim() {
  const refresh = useCapacityRefresh();
  return useMutation({ mutationFn: (id: string) => networkApi.releaseClaim(id), onSuccess: refresh });
}

export function useObserve(kind: 'asset' | 'cable', id: string) {
  const refresh = useCapacityRefresh();
  return useMutation({
    mutationFn: (body: Parameters<typeof networkApi.observe>[2]) => networkApi.observe(kind, id, body),
    onSuccess: refresh,
  });
}

// ── Maintenance change sets (chunk 5.5) ──────────────────────
//   ['network','change-sets', params]   ['network','change-set', id]
// Publishing changes the live record itself: everything about the network is refetched.

export function useChangeSets(params: { status?: NetChangeSetStatus; record_id?: string }, enabled = true) {
  return useQuery({ queryKey: ['network', 'change-sets', params], queryFn: () => networkApi.changeSets(params), enabled });
}

export function useChangeSet(id: string | null) {
  return useQuery({ queryKey: ['network', 'change-set', id ?? ''], queryFn: () => networkApi.changeSet(id!), enabled: !!id });
}

function useChangeSetRefresh() {
  const qc = useQueryClient();
  return (published = false) => {
    for (const k of ['change-sets', 'change-set']) qc.invalidateQueries({ queryKey: ['network', k] });
    if (published) qc.invalidateQueries({ queryKey: ['network'] });       // the plant changed: records, layers, timelines
    qc.invalidateQueries({ queryKey: ['history'] });
  };
}

export function useProposeChange() {
  const refresh = useChangeSetRefresh();
  return useMutation({
    mutationFn: async (v: { setId: string | null; ticket?: string; title?: string; item: Parameters<typeof networkApi.addChangeItem>[1] }) => {
      const setId = v.setId ?? (await networkApi.openChangeSet(v.ticket ?? '', v.title ?? '')).id;
      return networkApi.addChangeItem(setId, v.item);
    },
    onSuccess: () => refresh(),
  });
}

export function useChangeSetStep() {
  const refresh = useChangeSetRefresh();
  return useMutation({
    mutationFn: (v: { setId: string; step: 'submit' | 'decide' | 'publish' | 'withdraw'; body?: { decision: 'APPROVE' | 'REJECT'; note?: string | null } }) =>
      networkApi.changeSetStep(v.setId, v.step, v.body),
    onSuccess: (_d, v) => refresh(v.step === 'publish'),
  });
}

export function useRemoveChangeItem() {
  const refresh = useChangeSetRefresh();
  return useMutation({ mutationFn: (v: { setId: string; itemId: string }) => networkApi.removeChangeItem(v.setId, v.itemId), onSuccess: () => refresh() });
}

/** A live asset's or cable's life, design to maintenance (chunk 5.1) */
export function useTimeline(kind: 'asset' | 'cable' | 'duct', id: string | null) {
  return useQuery({
    queryKey: ['network', 'timeline', kind, id ?? ''],
    queryFn: () => networkApi.timeline(kind, id!),
    enabled: !!id,
    staleTime: 30_000,
  });
}

export function useSyncUploaded() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: networkApi.syncUploaded,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: networkKeys.layers });
      qc.invalidateQueries({ queryKey: networkKeys.bounds });
    },
  });
}

// ── Topology (Phase 3) ───────────────────────────────────────
//   ['network','connections', id]   fed from / feeds
//   ['network','utilisation', id]   capacity in use
//   ['network','trace', id, dir]    one trace
//   ['network','fibres', cableId]   TIA-598 fibre list
// A new or removed link changes both ends' connections and utilisation,
// the tiles (utilisation is in them) and any trace — invalidated by prefix.

export function useConnections(assetId: string | null) {
  return useQuery({
    queryKey: ['network', 'connections', assetId ?? ''],
    queryFn: () => networkApi.connections(assetId!),
    enabled: !!assetId,
  });
}

export function useUtilisation(assetId: string | null) {
  return useQuery({
    queryKey: ['network', 'utilisation', assetId ?? ''],
    queryFn: () => networkApi.utilisation(assetId!),
    enabled: !!assetId,
  });
}

export function useTrace(assetId: string | null, direction: NetTraceDirection) {
  return useQuery({
    queryKey: ['network', 'trace', assetId ?? '', direction],
    queryFn: () => networkApi.trace(assetId!, direction),
    enabled: !!assetId,
    staleTime: 30_000,
  });
}

function invalidateTopology(qc: ReturnType<typeof useQueryClient>) {
  for (const k of ['connections', 'utilisation', 'trace']) qc.invalidateQueries({ queryKey: ['network', k] });
  qc.invalidateQueries({ queryKey: networkKeys.layers });
}

export function useCreateConnection() {
  const qc = useQueryClient();
  return useMutation({ mutationFn: networkApi.createConnection, onSuccess: () => invalidateTopology(qc) });
}

export function useConfirmConnection() {
  const qc = useQueryClient();
  const refreshPaths = usePathRefresh();
  return useMutation({
    mutationFn: networkApi.confirmConnection,
    onSuccess: () => {
      invalidateTopology(qc);
      refreshPaths();
      for (const key of ['cable', 'claims', 'connection-preview']) {
        void qc.invalidateQueries({ queryKey: ['network', key] });
      }
    },
  });
}

export function useDeleteConnection() {
  const qc = useQueryClient();
  return useMutation({ mutationFn: networkApi.deleteConnection, onSuccess: () => invalidateTopology(qc) });
}

export function useFibres(cableId: string | null) {
  return useQuery({
    queryKey: ['network', 'fibres', cableId ?? ''],
    queryFn: () => networkApi.fibres(cableId!),
    enabled: !!cableId,
  });
}

export function useSetFibre(cableId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ fiberNo, status }: { fiberNo: number; status: NetFibreStatus }) => networkApi.setFibre(cableId, fiberNo, status),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['network', 'fibres', cableId] }),
  });
}
