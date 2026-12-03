// ============================================================
// OPSYN NETWORK MAP — asset search (WAI-ARIA combobox).
// "Search by" narrows the match to code or name. Results come from
// GET /network/search in live mode, or the open map dataset, so every
// result can be flown to and selected.
// Keys: ↑/↓ move, Enter chooses, Esc clears.
// ============================================================

import { useEffect, useId, useRef, useState } from 'react';
import { Search, X } from 'lucide-react';
import type { NetAssetSummary, NetAssetType } from '@shared';
import type { NetworkSearchField } from '../../api/network.api';
import { useAssetSearch } from './queries';
import { markerDataUrl } from './markerImages';
import { LIFECYCLE_LABEL } from './symbology';
import s from './NetworkMap.module.css';

type SearchField = NetworkSearchField | 'coordinates';

const FIELDS: { id: SearchField; label: string }[] = [
  { id: 'any', label: 'Code or name' },
  { id: 'code', label: 'Code' },
  { id: 'name', label: 'Name' },
  { id: 'coordinates', label: 'Coordinates' },
];

const DECIMAL_PAIR = /^([+-]?(?:\d+(?:\.\d*)?|\.\d+))(?:\s*,\s*|\s+)([+-]?(?:\d+(?:\.\d*)?|\.\d+))$/;

function useDebounced<T>(value: T, ms: number): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = window.setTimeout(() => setV(value), ms);
    return () => window.clearTimeout(t);
  }, [value, ms]);
  return v;
}

export interface MapSearchItem {
  id: string;
  code: string;
  name: string;
  label: string;
  icon?: NetAssetType;
  status?: string;
  choose: () => void;
}

export interface MapSearchScope {
  label: string;
  items: MapSearchItem[];
  pending: boolean;
  error: boolean;
}

function matchItems(items: MapSearchItem[], term: string, field: NetworkSearchField) {
  const query = term.trim().toLowerCase();
  const score = (value: string) => value === query ? 3 : value.startsWith(query) ? 2 : value.includes(query) ? 1 : 0;
  return items.map(item => ({
    item,
    rank: Math.max(field === 'name' ? 0 : score(item.code.toLowerCase()),
      field === 'code' ? 0 : score(item.name.toLowerCase())),
  })).filter(result => result.rank > 0).sort((a, b) => b.rank - a.rank)
    .slice(0, 20).map(result => result.item);
}

interface Props {
  scope?: MapSearchScope;
  typeLabel: (type: NetAssetType) => string;
  onChoose:  (asset: NetAssetSummary) => void;
  onCoordinates: (lat: number, lng: number) => void;
}

export function MapSearch({ scope, typeLabel, onChoose, onCoordinates }: Props) {
  const [q, setQ] = useState('');
  const [field, setField] = useState<SearchField>('any');
  const [coordinateError, setCoordinateError] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const listId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const toggleRef = useRef<HTMLButtonElement>(null);
  const term = useDebounced(q, 200);
  const coordinates = field === 'coordinates';
  const live = useAssetSearch(scope || coordinates ? '' : term, coordinates ? 'any' : field);
  const results: MapSearchItem[] = term.trim().length < 2 || coordinates ? [] : scope
    ? matchItems(scope.items, term, field)
    : (live.data ?? []).map(asset => ({
      id: asset.id, code: asset.asset_code, name: asset.name ?? '', label: typeLabel(asset.asset_type),
      icon: asset.asset_type, status: LIFECYCLE_LABEL[asset.lifecycle_status], choose: () => onChoose(asset),
    }));
  const isError = scope ? scope.error : live.isError;
  const isFetching = scope ? scope.pending : live.isFetching;
  const inputLabel = scope ? `Find an item in this ${scope.label}` : 'Find an asset';
  const showList = expanded && !coordinates && open && q.trim().length >= 2;

  useEffect(() => {
    if (expanded) inputRef.current?.focus();
  }, [expanded]);

  const collapse = () => {
    setQ('');
    setCoordinateError(false);
    setOpen(false);
    setExpanded(false);
    toggleRef.current?.focus();
  };

  const choose = (item: MapSearchItem) => {
    item.choose();
    collapse();
  };

  const goToCoordinates = () => {
    const pair = DECIMAL_PAIR.exec(q.trim());
    if (pair) {
      const lat = Number(pair[1]);
      const lng = Number(pair[2]);
      if (Math.abs(lat) <= 90 && Math.abs(lng) <= 180) {
        onCoordinates(lat, lng);
        collapse();
        return;
      }
    }
    setCoordinateError(true);
    inputRef.current?.focus();
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'ArrowDown') { e.preventDefault(); setOpen(true); setActive(i => Math.min(i + 1, Math.max(results.length - 1, 0))); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setActive(i => Math.max(i - 1, 0)); }
    else if (e.key === 'Enter' && showList && q === term && results[active]) { e.preventDefault(); choose(results[active]); }
  };

  return (
    <div className={s.search} data-expanded={expanded} onKeyDown={e => {
      if (expanded && e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        collapse();
      }
    }}>
      <form className={s.searchBar} onSubmit={e => {
        e.preventDefault();
        if (coordinates) goToCoordinates();
      }}>
        <button
          ref={toggleRef}
          type="button"
          className={s.searchToggle}
          aria-label={expanded ? 'Close asset search' : 'Open asset search'}
          aria-expanded={expanded}
          onClick={() => expanded ? collapse() : setExpanded(true)}
        >
          {expanded ? <X size={16} aria-hidden /> : <Search size={16} aria-hidden />}
        </button>
        {expanded && <>
          <label className={s.srOnly} htmlFor={`${listId}-field`}>Search by</label>
          <select
            id={`${listId}-field`}
            className={s.searchField}
            value={field}
            onChange={e => {
              const next = e.target.value as SearchField;
              if (coordinates || next === 'coordinates') setQ('');
              setField(next);
              setCoordinateError(false);
              setActive(0);
            }}
          >
            {FIELDS.map(f => <option key={f.id} value={f.id}>{f.label}</option>)}
          </select>
          <div className={s.searchInputWrap}>
            <input
              ref={inputRef}
              className={s.searchInput}
              type="search"
              role={coordinates ? undefined : 'combobox'}
              aria-label={coordinates ? 'Latitude, longitude' : inputLabel}
              aria-expanded={coordinates ? undefined : showList}
              aria-controls={coordinates ? undefined : listId}
              aria-autocomplete={coordinates ? undefined : 'list'}
              aria-invalid={coordinateError || undefined}
              aria-describedby={coordinateError ? `${listId}-coordinate-error` : undefined}
              aria-activedescendant={showList && results[active] ? `${listId}-${active}` : undefined}
              placeholder={coordinates ? 'Lat, lng' : inputLabel}
              value={q}
              onChange={e => { setQ(e.target.value); setCoordinateError(false); setOpen(true); setActive(0); }}
              onFocus={() => setOpen(true)}
              onBlur={() => setOpen(false)}
              onKeyDown={coordinates ? undefined : onKeyDown}
              autoComplete="off"
            />
          </div>
          {coordinates && <button type="submit" className={s.searchGo}>Go</button>}
        </>}
      </form>

      {coordinateError && (
        <p id={`${listId}-coordinate-error`} role="alert" className={`${s.results} ${s.resultNote}`}>
          Enter latitude (−90 to 90), then longitude (−180 to 180), e.g. 6.5244, 3.3792.
        </p>
      )}

      {showList && (
        <ul id={listId} role="listbox" aria-label={scope ? 'Matching items' : 'Matching assets'} className={s.results}>
          {results.map((a, i) => (
            <li
              key={a.id}
              id={`${listId}-${i}`}
              role="option"
              aria-selected={i === active}
              className={s.result}
              onMouseDown={e => { e.preventDefault(); choose(a); }}
              onMouseEnter={() => setActive(i)}
            >
              {a.icon ? <img src={markerDataUrl(a.icon)} alt="" width={28} height={28} /> : <span aria-hidden="true" />}
              <span style={{ minWidth: 0 }}>
                <span className={s.resultCode}>{a.code || a.name}</span>
                <span className={s.resultMeta}>
                  {a.label}{a.code && a.name && a.name !== a.code ? `, ${a.name}` : ''}
                </span>
              </span>
              {a.status && <span className={s.resultMeta}>{a.status}</span>}
            </li>
          ))}
          {!results.length && (
            <li className={s.resultNote} role="presentation">
              {isError ? 'Search is unavailable right now. Try again in a moment.'
                : isFetching ? 'Searching…'
                : scope ? `No item in this ${scope.label} matches "${term.trim()}".`
                : `No asset in service matches "${term.trim()}". Check the code, or search by name instead.`}
            </li>
          )}
        </ul>
      )}
    </div>
  );
}
