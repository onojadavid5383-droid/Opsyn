// ============================================================
// OPSYN — the secondary (section) navigation
// SectionMenu  desktop/laptop: a docked GLASS sidebar listing the current
//              area's pages — floating, visibly distinct from the solid
//              primary sidebar. Only for areas that have sub-pages.
// SectionTabs  tablet/field: the same pages as a scrollable tab strip.
// ============================================================

import { Link } from 'react-router-dom';
import { ChevronRight } from 'lucide-react';
import { useLayoutEffect, useRef } from 'react';
import { GlassSelect, GlassSidebar } from '../components/glass';
import type { ActiveNav, BadgeKey, NavArea } from './navigation';
import styles from './Shell.module.css';

export function TaskPageDropdown({ area, active, onNavigate }: {
  area: NavArea & { pages: NonNullable<NavArea['pages']> };
  active: ActiveNav;
  onNavigate: (path: string) => void;
}) {
  return (
    <div className={styles.taskPageDropdown}>
      <GlassSelect
        ariaLabel="Task section"
        value={active.page?.path ?? area.path}
        onChange={onNavigate}
        options={area.pages.map(page => ({ label: page.label, value: page.path }))}
        compact
      />
    </div>
  );
}

interface Props {
  area:    NavArea & { pages: NonNullable<NavArea['pages']> };
  active:  ActiveNav;
  badges:  Record<BadgeKey, number>;
}

export function SectionMenu({ area, active, badges, open, onOpenChange }: Props & {
  open: boolean; onOpenChange: (open: boolean) => void;
}) {
  return (
    <GlassSidebar
      open={open}
      onOpenChange={onOpenChange}
      label={`${area.label} pages`}
      title={<span className={styles.sectionTitle}><area.icon size={18} aria-hidden="true" />{area.label}</span>}
      className={styles.sectionMenu}
      hideClose
    >
      <ul className={styles.sectionList}>
        {area.pages.map(page => {
          const count = page.badge ? badges[page.badge] : 0;
          return (
            <li key={page.id}>
              <Link
                to={page.path}
                className={`liquid-glass-item ${styles.sectionLink}`}
                aria-current={active.page?.id === page.id ? 'page' : undefined}
              >
                <span className={styles.sectionLabel}>{page.label}</span>
                {count > 0 && (
                  <span className={`${styles.count} ${styles.countAlert}`}>
                    <span aria-hidden="true">{count}</span>
                    <span className="sr-only">, {count} pending</span>
                  </span>
                )}
                {active.page?.id === page.id && <ChevronRight size={15} aria-hidden="true" />}
              </Link>
            </li>
          );
        })}
      </ul>
    </GlassSidebar>
  );
}

export function SectionTabs({ area, active }: Omit<Props, 'badges'>) {
  const activeTab = useRef<HTMLAnchorElement>(null);
  const activePageId = active.page?.id;
  useLayoutEffect(() => {
    activeTab.current?.scrollIntoView?.({ block: 'nearest', inline: 'nearest' }); // absent in jsdom
  }, [activePageId]);

  return (
    <nav className={styles.tabs} aria-label={`${area.label} pages`}>
      {area.pages.map(page => (
        <Link
          key={page.id}
          to={page.path}
          className={styles.tab}
          ref={activePageId === page.id ? activeTab : undefined}
          aria-current={activePageId === page.id ? 'page' : undefined}
        >
          {page.label}
        </Link>
      ))}
    </nav>
  );
}
