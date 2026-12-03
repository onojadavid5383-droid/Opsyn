// ============================================================
// OPSYN APP SHELL — src/layouts/AppShell.tsx   (Phase 3 rebuild)
//
//   PrimarySidebar  solid, labelled, collapsible (remembered)      ≥1024px
//   TopBar          breadcrumbs · search (Ctrl K) · theme · notifications · account
//   HealthBar       open outages by severity · SLA risk · on call · freshness
//   SectionMenu     GLASS secondary sidebar for areas with sub-pages ≥1024px
//   SectionTabs     the same pages as a tab strip                  <1024px
//   NavDrawer       full navigation in a drawer                    <1024px
//   BottomNav       Home · Alarms · Map · Tasks · Menu             <768px
//   CommandPalette  every destination + shell actions
//
// Navigation data: ./navigation.ts. Page contract unchanged: <Outlet/> sits
// in a clipping flex column and each page owns its own scroll container.
// ============================================================

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Outlet, useLocation, useNavigate } from 'react-router-dom';
import { GlassCommandPalette, useCommandPaletteShortcut } from '../components/glass';
import ToastContainer from '../components/ui/Toast';
import { useShellLayout } from '../hooks/useMediaQuery';
import { useAuthStore } from '../store/auth.store';
import { useShellStore } from '../store/shell.store';
import { useThemeStore } from '../store/theme.store';
import BottomNav from './BottomNav';
import HealthBar from './HealthBar';
import NavDrawer from './NavDrawer';
import { resolveNav } from './navigation';
import PageBoundary from './PageBoundary';
import PrimarySidebar from './PrimarySidebar';
import { NavTree } from './PrimarySidebar';
import OpsynMark from '../components/brand/OpsynMark';
import { Menu } from 'lucide-react';
import { Link } from 'react-router-dom';
import { SectionMenu, SectionTabs, TaskPageDropdown } from './SectionMenu';
import { buildShellCommands } from './shellCommands';
import TopBar from './Topbar';
import { useShellData } from './useShellData';
import styles from './Shell.module.css';
import { ShellSlotsContext } from './ShellSlots';

export default function AppShell() {
  const { pathname, search } = useLocation();
  const navigate = useNavigate();
  const layout = useShellLayout();
  const active = useMemo(() => resolveNav(pathname, search), [pathname, search]);
  const data = useShellData();
  const designWorkspace = pathname === '/network' && !!new URLSearchParams(search).get('design');
  const networkWorkspace = pathname === '/network';
  const infrastructureMap = pathname === '/infrastructure' && new URLSearchParams(search).get('tab') === 'map';

  const { sidebar, setSidebar, sectionMenu, setSectionMenu } = useShellStore();
  const setTheme = useThemeStore(s => s.setPreference);
  const clearAuth = useAuthStore(s => s.clearAuth);

  const [navOpen, setNavOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [manualTools, setManualTools] = useState<HTMLDivElement | null>(null);
  const [designToolbar, setDesignToolbar] = useState<HTMLDivElement | null>(null);
  const [designTitle, setDesignTitle] = useState<HTMLDivElement | null>(null);
  const slots = useMemo(() => ({ manualTools, designToolbar, designTitle }), [manualTools, designToolbar, designTitle]);
  const designMenuRef = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    if (!networkWorkspace) return;
    const dismiss = (event: PointerEvent) => {
      const menu = designMenuRef.current;
      if (menu?.open && event.target instanceof Node && !menu.contains(event.target)) menu.open = false;
    };
    document.addEventListener('pointerdown', dismiss);
    return () => document.removeEventListener('pointerdown', dismiss);
  }, [networkWorkspace]);

  // No saved choice: expanded on desktop, collapsed on laptop
  const collapsed = sidebar ? sidebar === 'collapsed' : layout === 'laptop';
  const compact = layout === 'tablet' || layout === 'field';
  const toggleSidebar = useCallback(
    () => setSidebar(collapsed ? 'expanded' : 'collapsed'),
    [collapsed, setSidebar],
  );

  const area = active.area?.pages?.length ? { ...active.area, pages: active.area.pages } : null;
  const taskArea = area?.id === 'tasks' ? area : null;
  const sectionDocked = !!area && area.id !== 'tasks' && !compact && sectionMenu && !infrastructureMap;
  const criticalOpen = data.health.bySeverity.critical > 0;

  const openPalette = useCallback(() => setPaletteOpen(true), []);
  useCommandPaletteShortcut(openPalette);

  const commands = useMemo(() => buildShellCommands({
    navigate,
    setTheme,
    toggleSidebar: compact ? undefined : toggleSidebar,
    signOut: () => { clearAuth(); navigate('/login'); },
  }), [navigate, setTheme, compact, toggleSidebar, clearAuth]);

  // Browser tab names the page (and the open-alarm count when there is one)
  const title = active.crumbs[active.crumbs.length - 1]?.label ?? 'OpSyn';
  useEffect(() => {
    const alarms = data.health.open;
    document.title = `${alarms > 0 ? `(${alarms}) ` : ''}${title} · OpSyn`;
  }, [title, data.health.open]);

  // Route change: move focus to the new page's heading (or <main>) so screen
  // readers announce the page and keyboard users start from its top.
  // Skipped on first load and for query-only changes (tabs, filters), and
  // never pulls focus out of an open dialog.
  const mainRef = useRef<HTMLElement>(null);
  const firstPath = useRef(true);
  useEffect(() => {
    if (firstPath.current) { firstPath.current = false; return; }
    const main = mainRef.current;
    if (!main) return;
    main.scrollTop = 0;
    let frame = 0;
    let tries = 0;
    // If the user moves focus themselves while the page loads (e.g. opens a picker), leave it there: taking it
    // would close what they just opened (the Task section list snapped shut ~450 ms after an early click).
    const startedOn = document.activeElement;
    const focusPage = () => {
      const active = document.activeElement;
      if (active?.closest('[role="dialog"], [role="alertdialog"]')) return;
      if (active && active !== startedOn && active !== document.body && active !== main) return;
      const h1 = main.querySelector<HTMLElement>('h1');
      if (!h1 && tries++ < 30) { frame = requestAnimationFrame(focusPage); return; } // lazy route still loading
      const target = h1 ?? main;
      if (h1 && !h1.hasAttribute('tabindex')) h1.setAttribute('tabindex', '-1');
      target.focus({ preventScroll: true });
    };
    frame = requestAnimationFrame(focusPage);
    return () => cancelAnimationFrame(frame);
  }, [pathname]);

  return (
    <ShellSlotsContext.Provider value={slots}>
    <div
      className={`${styles.shell} liquid-glass-backdrop`}
      data-layout={layout}
      data-sidebar={collapsed ? 'collapsed' : 'expanded'}
      data-design-workspace={networkWorkspace || undefined}
    >
      <a href="#main" className={styles.skip}>Skip to content</a>

      {networkWorkspace && !compact ? (
        <aside className={styles.designSidebar} aria-label="Primary">
          <Link to="/dashboard" className={styles.brand} aria-label="OpSyn — Command Center">
            <OpsynMark size={28} glow={false} />
          </Link>
          <details ref={designMenuRef} className={styles.designNavigation} onKeyDown={event => {
            if (event.key === 'Escape') {
              event.currentTarget.open = false;
              event.currentTarget.querySelector('summary')?.focus();
            }
          }}>
            <summary aria-label="Toggle app navigation" title="App navigation"><Menu size={20} aria-hidden /></summary>
            <div className={styles.designNavigationPanel}>
              <NavTree active={active} badges={data.badges} criticalOpen={criticalOpen}
                onNavigate={() => { if (designMenuRef.current) designMenuRef.current.open = false; }} />
            </div>
          </details>
          <div ref={setManualTools} id="manual-tools-slot" className={styles.manualToolsSlot} />
        </aside>
      ) : <PrimarySidebar
        active={active}
        badges={data.badges}
        collapsed={collapsed}
        criticalOpen={criticalOpen}
        onToggle={toggleSidebar}
      />}

      <TopBar
        active={active}
        layout={layout}
        unreadCount={data.unreadCount}
        onOpenNav={() => setNavOpen(true)}
        onOpenPalette={openPalette}
        titleSlot={designWorkspace ? setDesignTitle : undefined}
        sectionMenu={area && area.id !== 'tasks' && !compact && !infrastructureMap ? { open: sectionMenu, onToggle: () => setSectionMenu(!sectionMenu) } : undefined}
      />

      {designWorkspace ? <div ref={setDesignToolbar} id="design-toolbar-slot" className={styles.designToolbarSlot} /> : <HealthBar
        health={data.health}
        onCall={data.onCall}
        updatedAt={data.updatedAt}
        stale={data.stale}
        loading={data.loading}
      />}

      {area && area.id !== 'tasks' && compact && !infrastructureMap && <SectionTabs area={area} active={active} />}

      <div className={styles.main} data-section-menu={sectionDocked || undefined}>
        {sectionDocked && area && (
          <div className={styles.sectionCell}>
            <SectionMenu
              area={area}
              active={active}
              badges={data.badges}
              open
              onOpenChange={setSectionMenu}
            />
          </div>
        )}
        <main id="main" ref={mainRef} tabIndex={-1} className={styles.page} data-map-page={networkWorkspace || infrastructureMap || undefined}>
          {taskArea && <TaskPageDropdown area={taskArea} active={active} onNavigate={navigate} />}
          {/* Keyed by route: navigating away always clears a page error */}
          <PageBoundary key={pathname}>
            <Outlet />
          </PageBoundary>
        </main>
      </div>

      {layout === 'field' && (
        <BottomNav active={active} badges={data.badges} criticalOpen={criticalOpen} onOpenMenu={() => setNavOpen(true)} />
      )}

      <NavDrawer
        open={navOpen && compact}
        onOpenChange={setNavOpen}
        active={active}
        badges={data.badges}
        criticalOpen={criticalOpen}
      />

      <GlassCommandPalette open={paletteOpen} onClose={() => setPaletteOpen(false)} commands={commands} />

      {/* Toast overlay — fixed, outside grid flow */}
      <ToastContainer />
    </div>
    </ShellSlotsContext.Provider>
  );
}
