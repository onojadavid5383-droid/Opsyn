import { useId, useRef, useState } from 'react';
import { ArrowLeft, ArrowLeftRight, Cable, ChevronDown, GitFork, History, Link2, Move, PencilLine, Plus, Scissors, Spline, Trash2, Unlink2 } from 'lucide-react';
import type { PickedAsset, PickedCable } from '../NetworkLayers';
import s from '../NetworkMap.module.css';
import type { EditTarget, EditTool } from './editMachine';
import { useDesignMapStore } from './designStore';

export function DesignFeatureActions({ picked, onClose, onHistory }: {
  picked: PickedAsset | PickedCable;
  onClose: () => void;
  onHistory?: () => void;
}) {
  const send = useDesignMapStore(state => state.send);
  const runOperation = useDesignMapStore(state => state.runner);
  const [editing, setEditing] = useState(false);
  const [editingEnds, setEditingEnds] = useState(false);
  const optionsId = useId();
  const editButton = useRef<HTMLButtonElement>(null);
  const [lng, lat] = picked.lngLat;
  const location = { id: picked.id, code: picked.asset_code, lng, lat };
  const target: EditTarget = picked.kind === 'asset'
    ? { ...location, kind: 'asset', assetType: picked.asset_type }
    : { ...location, kind: 'cable', category: picked.cable_category };
  const endpoints = picked.kind === 'cable' && picked.cable_category === 'BOX_TO_BOX' ? picked.endpoints : undefined;

  const start = (tool: EditTool, subtype?: string) => () => {
    onClose();
    send({ type: 'TOOL', tool, start: target, subtype });
  };
  const apply = (tool: EditTool, subtype?: string) => () => {
    onClose();
    send({ type: 'TOOL', tool, subtype });
    send({ type: 'CLICK', target });
  };
  const edits = picked.kind === 'asset' ? [
    { label: 'Move device', icon: Move, run: start('move') },
    { label: 'Draw cable', icon: Cable, run: start('cable', 'BOX_TO_BOX') },
    { label: 'Draw drop', icon: Spline, run: start('cable', 'DROP') },
    { label: 'Set feed', icon: GitFork, run: start('connect') },
  ] : [
    { label: 'Edit vertices', icon: Spline, run: start('redraw') },
    { label: 'Split here', icon: Scissors, run: apply('split') },
    { label: 'Split with closure', icon: Plus, run: apply('split', 'CLOSURE') },
    ...(endpoints ? [{ label: 'Cable ends', icon: ArrowLeftRight, run: () => setEditingEnds(true) }] : []),
  ];

  return (
    <div className={s.popupEditActions} role="group" aria-label="Design actions" onKeyDown={event => {
      if (event.key !== 'Escape' || !editing) return;
      event.stopPropagation();
      setEditing(false);
      setEditingEnds(false);
      editButton.current?.focus();
    }}>
      <button ref={editButton} type="button" className={`${s.popupEditOption} ${s.popupEditToggle}`}
        aria-label="Edit" title="Edit" aria-expanded={editing} aria-controls={optionsId}
        onClick={() => { setEditing(open => !open); setEditingEnds(false); }}>
        <PencilLine size={17} aria-hidden /> <ChevronDown size={11} className={s.popupEditChevron} aria-hidden />
      </button>
      <button type="button" className={`${s.popupEditOption} ${s.popupDelete}`} onClick={apply('delete')}
        aria-label="Delete" title="Delete (Undo brings it back)">
        <Trash2 size={17} aria-hidden />
      </button>
      {onHistory && (
        <button type="button" className={`${s.popupEditOption} ${s.popupHistory}`}
          aria-label="History" title="History" onClick={onHistory}>
          <History size={17} aria-hidden />
        </button>
      )}
      <div id={editingEnds ? undefined : optionsId} className={s.popupEditOptions} hidden={!editing || editingEnds}>
        {edits.map(({ label, icon: Icon, run }) => (
          <button key={label} type="button" className={s.popupEditOption} aria-label={label} title={label} onClick={run}>
            <Icon size={17} aria-hidden />
          </button>
        ))}
      </div>
      {editing && editingEnds && endpoints && target.kind === 'cable' && (
        <div id={optionsId} className={s.popupCableEnds} role="group" aria-label="Cable ends">
          {(['start', 'end'] as const).map(side => {
            const endpoint = endpoints[side];
            const label = side === 'start' ? 'Start' : 'End';
            return (
              <div className={s.popupCableEnd} key={side}>
                <span>{label} <strong>{endpoint.code || (endpoint.assetId ? 'Connected' : 'Disconnected')}</strong></span>
                <button type="button" className={s.popupEditOption}
                  aria-label={`${endpoint.assetId ? 'Reconnect' : 'Connect'} cable ${side}`}
                  title={`${endpoint.assetId ? 'Reconnect' : 'Connect'} cable ${side}`}
                  onClick={() => {
                    onClose();
                    const [endLng, endLat] = endpoint.lngLat ?? picked.lngLat;
                    send({ type: 'TOOL', tool: 'reconnect', subtype: side,
                      start: { ...target, lng: endLng, lat: endLat, expectedAssetId: endpoint.assetId } });
                  }}>
                  {endpoint.assetId ? <ArrowLeftRight size={17} aria-hidden /> : <Link2 size={17} aria-hidden />}
                </button>
                {endpoint.assetId && (
                  <button type="button" className={`${s.popupEditOption} ${s.popupDisconnect}`}
                    aria-label={`Disconnect cable ${side}`} title={`Disconnect cable ${side}`} disabled={!runOperation}
                    onClick={() => {
                      onClose();
                      runOperation?.({ op: 'SET_CABLE_END', id: target.id, end: side,
                        expected_asset_id: endpoint.assetId, asset_id: null });
                    }}>
                    <Unlink2 size={17} aria-hidden />
                  </button>
                )}
              </div>
            );
          })}
          <button type="button" className={s.popupEditOption} aria-label="Back to edit tools"
            title="Back to edit tools" onClick={() => setEditingEnds(false)}>
            <ArrowLeft size={17} aria-hidden />
          </button>
        </div>
      )}
    </div>
  );
}
