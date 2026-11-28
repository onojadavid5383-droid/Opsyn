// ============================================================
// OPSYN APP.TSX — Router tree, layout switch, auth boundary
// ============================================================

import { Suspense, lazy, useEffect } from 'react';
import { BrowserRouter, Routes, Route, Navigate, useLocation } from 'react-router-dom';
import { QueryClient, QueryClientProvider, useQueryClient } from '@tanstack/react-query';
import { useAuthStore } from './store/auth.store';
import AppShell from './layouts/AppShell';
import AuthLayout from './layouts/AuthLayout';
import { bootstrapSession, refreshSession } from './api/client';

// ── Lazy-loaded pages (code splitting) ───────────────────────
const LoginPage          = lazy(() => import('./pages/auth/LoginPage'));
const ActivatePage       = lazy(() => import('./pages/auth/ActivatePage'));
const DashboardPage      = lazy(() => import('./pages/dashboard/DashboardPage'));
const TasksPage          = lazy(() => import('./pages/tasks/TasksPage'));
const DeptInboxPage      = lazy(() => import('./pages/tasks/DeptInboxPage'));
const DeletedTasksPage          = lazy(() => import('./pages/tasks/DeletedTasksPage'));
const AssignmentAnalyticsPage   = lazy(() => import('./pages/tasks/AssignmentAnalyticsPage'));
const ProjectsPage        = lazy(() => import('./pages/projects/ProjectsPage'));
const ProjectDetailPage   = lazy(() => import('./pages/projects/ProjectDetailPage'));
const ProjectPipelinePage = lazy(() => import('./pages/projects/ProjectPipelinePage'));
const OutagePage         = lazy(() => import('./pages/outage/OutagePage'));
const OutageDetailPage   = lazy(() => import('./pages/outage/OutageDetailPage'));
const StaffListPage      = lazy(() => import('./pages/staff/StaffListPage'));
const StaffDetailPage    = lazy(() => import('./pages/staff/StaffDetailPage'));
const StaffCreatePage    = lazy(() => import('./pages/staff/StaffCreatePage'));
const OnboardingPage     = lazy(() => import('./pages/onboarding/OnboardingPage'));
const RolesPage          = lazy(() => import('./pages/roles/RolesPage'));
const NotificationsPage  = lazy(() => import('./pages/notifications/NotificationsPage'));
const ReportsPage        = lazy(() => import('./pages/reports/ReportsPage'));
const AuditPage              = lazy(() => import('./pages/audit/AuditPage'));
const WorkflowBuilderPage    = lazy(() => import('./pages/org/WorkflowBuilderPage'));
const InfrastructurePage     = lazy(() => import('./pages/infrastructure/InfrastructurePage'));
const SettingsPage           = lazy(() => import('./pages/settings/SettingsPage'));
const ActivityPage           = lazy(() => import('./pages/activity/ActivityPage'));
const FormBuilderPage        = lazy(() => import('./pages/forms/FormBuilderPage'));
const ShiftSchedulerPage          = lazy(() => import('./pages/shifts/ShiftSchedulerPage'));
const InfrastructureSettingsPage  = lazy(() => import('./pages/infrastructure/InfrastructureSettingsPage'));
const InfrastructureUploadPage    = lazy(() => import('./pages/infrastructure/InfrastructureUploadPage'));
const InfrastructureDeletionPage  = lazy(() => import('./pages/infrastructure/InfrastructureDeletionPage'));
const InfrastructureAuditPage     = lazy(() => import('./pages/infrastructure/InfrastructureAuditPage'));
const FttxDesignerListPage        = lazy(() => import('./pages/fttx-designer/FttxDesignerListPage'));
const FttxDesignerWizardPage      = lazy(() => import('./pages/fttx-designer/FttxDesignerWizardPage'));
const FttxCataloguePage           = lazy(() => import('./pages/fttx-designer/FttxCataloguePage'));
const NetworkMapPage              = lazy(() => import('./features/network-map/NetworkMapPage'));
const CataloguePage               = lazy(() => import('./pages/catalogue/CataloguePage'));
const BoqListPage                 = lazy(() => import('./pages/boq/BoqListPage'));
const BoqDetailPage               = lazy(() => import('./pages/boq/BoqDetailPage'));
const FirstRunWizard              = lazy(() => import('./pages/onboarding/FirstRunWizard'));
const CustomersPage               = lazy(() => import('./pages/customers/CustomersPage'));
const CustomerDetailPage          = lazy(() => import('./pages/customers/CustomerDetailPage'));
const CustomerFormBuilderPage     = lazy(() => import('./pages/customers/CustomerFormBuilderPage'));
const FormBuilderNewPage          = lazy(() => import('./pages/form-builder/FormBuilderNewPage'));
const FormPreviewPage             = lazy(() => import('./pages/form-builder/FormPreviewPage'));
const FormSubmissionsPage         = lazy(() => import('./pages/form-builder/FormSubmissionsPage'));
const SchemaMigrationsPage        = lazy(() => import('./pages/form-builder/SchemaMigrationsPage'));
const CollectionWorkspacePage = lazy(() => import('./features/field-collection/CollectionWorkspacePage'));
const CollectionConnectionsPage = lazy(() => import('./features/field-collection/CollectionConnectionsPage'));
const CollectionDiscoveryPage = lazy(() => import('./features/field-collection/CollectionDiscoveryPage'));
const CollectionPublicationsPage = lazy(() => import('./features/field-collection/CollectionPublicationsPage'));
const CaptureFormPage = lazy(() => import('./features/field-collection/CaptureFormPage'));
const MyPackagesPage = lazy(() => import('./features/field-collection/MyPackagesPage'));
const CaptureReviewPage = lazy(() => import('./features/field-collection/CaptureReviewPage'));
const FieldProgressPage = lazy(() => import('./features/field-collection/FieldProgressPage'));
const CollectionAssignmentsPage = lazy(() => import('./features/field-collection/CollectionAssignmentsPage'));
const CollectorSetupPage = lazy(() => import('./features/field-collection/CollectorSetupPage'));
const MyOdkSetupPage = lazy(() => import('./features/field-collection/MyOdkSetupPage'));

// ── Query client with sensible defaults ────────────────────
const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime:          2 * 60 * 1000,   // 2 minutes
      retry:              1,
      refetchOnWindowFocus: true,
    },
    mutations: {
      retry: 0,
    },
  },
});

// ── Auth guard ─────────────────────────────────────────────
function RequireAuth({ children }: { children: React.ReactNode }) {
  const isAuth        = useAuthStore(s => s.isAuth);
  const status        = useAuthStore(s => s.authStatus);
  const location = useLocation();
  if (status === 'initializing') return <PageSpinner />;
  if (!isAuth) return <Navigate to="/login" state={{ from: `${location.pathname}${location.search}` }} replace />;
  return <>{children}</>;
}

function AuthBootstrap() {
  const setUser = useAuthStore(s => s.setUser);
  const clearAuth = useAuthStore(s => s.clearAuth);
  const setIdleTimeoutMinutes = useAuthStore(s => s.setIdleTimeoutMinutes);
  const queryClient = useQueryClient();
  useEffect(() => {
    let active = true;
    localStorage.removeItem('opsyn_access_token');
    localStorage.removeItem('opsyn-auth');
    const channel = typeof BroadcastChannel !== 'undefined' ? new BroadcastChannel('opsyn-auth') : null;
    const expire = () => { clearAuth(); queryClient.clear(); window.location.assign('/login'); };
    window.addEventListener('opsyn:session-expired', expire);
    channel?.addEventListener('message', e => { if (e.data === 'logout') expire(); });
    const activity = () => { lastActivity.current = Date.now(); };
    const lastActivity = { current: Date.now() };
    let warned = false;
    for (const name of ['pointerdown', 'keydown', 'touchstart']) window.addEventListener(name, activity, { passive: true });
    const idleTimer = window.setInterval(() => {
      let idleFor = Date.now() - lastActivity.current;
      const idleLimitMs = useAuthStore.getState().idleTimeoutMinutes * 60_000;
      const warningAt = Math.max(0, idleLimitMs - 2 * 60_000);
      if (idleFor < warningAt) warned = false;
      if (idleFor >= warningAt && !warned && useAuthStore.getState().isAuth) {
        warned = true;
        if (window.confirm('You have been inactive. Your Opsyn session will end in two minutes. Continue working?')) {
          lastActivity.current = Date.now(); warned = false; idleFor = 0;
        }
      }
      if (idleFor > idleLimitMs && useAuthStore.getState().isAuth) {
        void import('./api/index').then(({ authApi }) => authApi.logout()).catch(() => undefined);
        channel?.postMessage('logout'); expire();
      }
    }, 60_000);
    const keepAliveTimer = window.setInterval(() => {
      if (useAuthStore.getState().isAuth && Date.now() - lastActivity.current < useAuthStore.getState().idleTimeoutMinutes * 60_000) {
        void refreshSession().catch(error => {
          const status = (error as { response?: { status?: number } })?.response?.status;
          if (status === 401 || status === 403) window.dispatchEvent(new CustomEvent('opsyn:session-expired'));
        });
      }
    }, 5 * 60_000);
    bootstrapSession().then(({ access_token, user, idle_timeout_minutes }) => {
      if (active) {
        setIdleTimeoutMinutes(idle_timeout_minutes);
        setUser(user, access_token, (user as typeof user & { tenant_id?: string }).tenant_id ?? null);
      }
    }).catch(() => {
      if (active) clearAuth();
    });
    return () => {
      active = false; window.clearInterval(idleTimer); window.clearInterval(keepAliveTimer); channel?.close();
      window.removeEventListener('opsyn:session-expired', expire);
      for (const name of ['pointerdown', 'keydown', 'touchstart']) window.removeEventListener(name, activity);
    };
  }, [clearAuth, queryClient, setIdleTimeoutMinutes, setUser]);
  return null;
}

// ── Page loading fallback ──────────────────────────────────
function PageSpinner() {
  return (
    <div style={{
      display: 'flex', alignItems: 'center', justifyContent: 'center',
      height: '100%', color: 'var(--chalk3)', fontSize: '13px',
      fontFamily: 'var(--font)',
    }}>
      <span style={{ opacity: 0.6 }}>Loading…</span>
    </div>
  );
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AuthBootstrap />
        <Suspense fallback={<PageSpinner />}>
          <Routes>
            {/* ── Public ── */}
            <Route element={<AuthLayout />}>
              <Route path="/login"    element={<LoginPage />} />
              <Route path="/activate" element={<ActivatePage />} />
              {/* Workspaces are provisioned by a platform administrator; self-service
                  sign-up no longer exists. Old links land on sign-in. */}
              <Route path="/register" element={<Navigate to="/login" replace />} />
            </Route>

            {/* ── Post-registration setup (auth required, no AppShell chrome) ── */}
            <Route path="/setup" element={<RequireAuth><FirstRunWizard /></RequireAuth>} />

            {/* ── Protected ── */}
            <Route element={<RequireAuth><AppShell /></RequireAuth>}>
              <Route index                    element={<Navigate to="/dashboard" replace />} />
              <Route path="dashboard"         element={<DashboardPage />} />
              <Route path="tasks"             element={<TasksPage />} />
              <Route path="tasks/internal"    element={<TasksPage key="internal" scope="internal" />} />
              <Route path="tasks/external"    element={<TasksPage key="external" scope="external" />} />
              <Route path="tasks/projects"    element={<ProjectsPage key="tasks" category="tasks" />} />
              <Route path="tasks/projects/:id"          element={<ProjectDetailPage />} />
              <Route path="tasks/projects/:id/pipeline" element={<ProjectPipelinePage />} />
              <Route path="tasks/inbox"       element={<DeptInboxPage />} />
              <Route path="tasks/deleted"     element={<DeletedTasksPage />} />
              <Route path="tasks/analytics"   element={<AssignmentAnalyticsPage />} />
              <Route path="projects"              element={<ProjectsPage />} />
              <Route path="projects/:id"          element={<ProjectDetailPage />} />
              <Route path="projects/:id/pipeline" element={<ProjectPipelinePage />} />
              <Route path="outage"            element={<OutagePage />} />
              <Route path="outage/:id"       element={<OutageDetailPage />} />
              <Route path="staff"             element={<StaffListPage />} />
              <Route path="staff/new"         element={<StaffCreatePage />} />
              <Route path="staff/:id"         element={<StaffDetailPage />} />
              <Route path="onboarding"        element={<OnboardingPage />} />
              <Route path="roles"             element={<RolesPage />} />
              <Route path="notifications"     element={<NotificationsPage />} />
              <Route path="reports"           element={<ReportsPage />} />
              <Route path="audit"             element={<AuditPage />} />
              <Route path="org/workflows"    element={<WorkflowBuilderPage />} />
              <Route path="infrastructure"          element={<InfrastructurePage />} />
              <Route path="catalogue"               element={<CataloguePage />} />
              <Route path="boqs"                    element={<BoqListPage />} />
              <Route path="boqs/:requestId"         element={<BoqDetailPage />} />
              <Route path="infrastructure/upload"    element={<InfrastructureUploadPage />} />
              <Route path="infrastructure/deletion"  element={<InfrastructureDeletionPage />} />
              <Route path="infrastructure/settings"  element={<InfrastructureSettingsPage />} />
              <Route path="infrastructure/audit"     element={<InfrastructureAuditPage />} />
              <Route path="fttx-designer"            element={<FttxDesignerListPage />} />
              <Route path="fttx-designer/catalogue"  element={<FttxCataloguePage />} />
              <Route path="fttx-designer/:runId"     element={<FttxDesignerWizardPage />} />
              <Route path="network"                  element={<NetworkMapPage />} />
              <Route path="settings"                  element={<SettingsPage />} />
              <Route path="settings/forms/:context"  element={<FormBuilderPage />} />
              <Route path="activity"                 element={<ActivityPage />} />
              <Route path="shifts"                   element={<ShiftSchedulerPage />} />
              <Route path="customers"               element={<CustomersPage />} />
              <Route path="customers/forms"         element={<CustomerFormBuilderPage />} />
              <Route path="customers/:id"           element={<CustomerDetailPage />} />
              <Route path="field-collection" element={<CollectionWorkspacePage />} />
              <Route path="field-collection/connections" element={<CollectionConnectionsPage />} />
              <Route path="field-collection/publications" element={<CollectionPublicationsPage />} />
              <Route path="field-collection/publications/:publicationId" element={<CollectionPublicationsPage />} />
              <Route path="field-collection/packages/:packageId/capture-form" element={<CaptureFormPage />} />
              <Route path="field-collection/my-packages" element={<MyPackagesPage />} />
              <Route path="field-collection/designs/:designId/review" element={<CaptureReviewPage />} />
              <Route path="field-collection/progress" element={<FieldProgressPage />} />
              <Route path="field-collection/assignments" element={<CollectionAssignmentsPage />} />
              <Route path="field-collection/assignments/new" element={<CollectionAssignmentsPage />} />
              <Route path="field-collection/assignments/:assignmentId" element={<CollectionAssignmentsPage />} />
              <Route path="field-collection/setup" element={<CollectorSetupPage />} />
              <Route path="field-collection/my-setup" element={<MyOdkSetupPage />} />
              <Route path="field-collection/:workId/discovery/:jobId?" element={<CollectionDiscoveryPage />} />
              <Route path="field-collection/:workId" element={<CollectionWorkspacePage />} />
              <Route path="form-builder"                              element={<FormBuilderNewPage />} />
              <Route path="form-builder/:schemaId"              element={<FormBuilderNewPage />} />
              <Route path="form-builder/:schemaId/preview"      element={<FormPreviewPage />} />
<Route path="form-builder/:schemaId/submissions"       element={<FormSubmissionsPage />} />
              <Route path="form-builder/:schemaId/migrations"        element={<SchemaMigrationsPage />} />
            </Route>

            {/* ── 404 fallback ── */}
            <Route path="*" element={<Navigate to="/dashboard" replace />} />
          </Routes>
        </Suspense>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
