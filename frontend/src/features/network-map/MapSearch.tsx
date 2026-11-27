// ============================================================
// OPSYN NETWORK MAP — asset search (WAI-ARIA combobox).
// "Search by" narrows the match to code or name. Results come from
// GET /network/search (live assets only, exact code first), so every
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

interface Props {
  typeLabel: (type: NetAssetType) => string;
  onChoose:  (asset: NetAssetSummary) => void;
  onCoordinates: (lat: number, lng: number) => void;
}

export function MapSearch({ typeLabel, onChoose, onCoordinates }: Props) {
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
  const { data, isFetching, isError } = useAssetSearch(coordinates ? '' : term, coordinates ? 'any' : field);
  const results = term.trim().length >= 2 ? data ?? [] : [];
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

  const choose = (a: NetAssetSummary) => {
    onChoose(a);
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
              aria-label={coordinates ? 'Latitude, longitude' : 'Find an asset'}
              aria-expanded={coordinates ? undefined : showList}
              aria-controls={coordinates ? undefined : listId}
              aria-autocomplete={coordinates ? undefined : 'list'}
              aria-invalid={coordinateError || undefined}
              aria-describedby={coordinateError ? `${listId}-coordinate-error` : undefined}
              aria-activedescendant={showList && results[active] ? `${listId}-${active}` : undefined}
              placeholder={coordinates ? 'Lat, lng' : 'Find an asset'}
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
        <ul id={listId} role="listbox" aria-label="Matching assets" className={s.results}>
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
              <img src={markerDataUrl(a.asset_type)} alt="" width={28} height={28} />
              <span style={{ minWidth: 0 }}>
                <span className={s.resultCode}>{a.asset_code}</span>
                <span className={s.resultMeta}>
                  {typeLabel(a.asset_type)}{a.name && a.name !== a.asset_code ? `, ${a.name}` : ''}
                </span>
              </span>
              <span className={s.resultMeta}>{LIFECYCLE_LABEL[a.lifecycle_status]}</span>
            </li>
          ))}
          {!results.length && (
            <li className={s.resultNote} role="presentation">
              {isError ? 'Search is unavailable right now. Try again in a moment.'
                : isFetching ? 'Searching…'
                : `No asset in service matches "${term.trim()}". Check the code, or search by name instead.`}
            </li>
          )}
        </ul>
      )}
    </div>
  );
}
