// ============================================================
// OPSYN SHARED TYPES — Frontend ↔ Backend Contract
// All API responses conform to these types
// ============================================================

// ── API Wrappers ────────────────────────────────────────────
export interface APIResponse<T> {
  data: T;
  message?: string;
  success: boolean;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  size: number;
  total_pages: number;
}

export interface ErrorDetail {
  field?: string;
  message: string;
  code: string;
}

export interface APIError {
  detail: ErrorDetail[] | string;
  status_code: number;
}

// ── Auth ────────────────────────────────────────────────────
export interface AuthUser {
  id: string;
  username: string;
  email: string;
  role: Role;
  role_level: number;
  is_active: boolean;
  staff_profile?: StaffProfileSummary;
}

export interface TokenResponse {
  access_token: string;
  token_type: 'bearer';
  expires_in: number;
}

export interface LoginRequest {
  email: string;
  password: string;
}

// ── Roles & Permissions ─────────────────────────────────────
export interface Role {
  id: string;
  name: string;
  level: number;
  is_system_role: boolean;
  description?: string;
}

export type RoleName =
  | 'Admin'
  | 'Manager'
  | 'Team Lead'
  | 'NOC Operator'
  | 'MEC Reviewer'
  | 'Executive Viewer'
  | 'Staff';

export interface Permission {
  id: string;
  key: string;
  description?: string;
}

export interface UserScope {
  id: string;
  user_id: string;
  scope_type: 'department' | 'team' | 'region' | 'system';
  scope_reference_id: string;
  granted_by: string;
  created_at: string;
}

export interface UserRoleHistory {
  id: string;
  old_role?: Role;
  new_role: Role;
  changed_by: string;
  changed_at: string;
}

// ── Organisation ────────────────────────────────────────────
export interface Department {
  id: string;
  name: string;
  head_user_id?: string;
  parent_id?: string;
  staff_count?: number;
  team_count?: number;
}

export interface Team {
  id: string;
  name: string;
  department_id: string;
  department?: Department;
  lead_user_id?: string;
  member_count?: number;
}

export interface Region {
  id: string;
  name: string;
  code: string;
  parent_id?: string;
}

// ── Staff ────────────────────────────────────────────────────
export type StaffStatus = 'active' | 'inactive' | 'suspended' | 'on_leave';
export type EmploymentType = 'permanent' | 'contract' | 'intern';

export interface StaffProfileSummary {
  id: string;
  staff_code: string;
  first_name: string;
  last_name: string;
  full_name: string;
  job_title?: string;
}

export interface StaffProfile {
  id: string;
  user_id: string;
  staff_code: string;
  first_name: string;
  last_name: string;
  full_name: string;
  phone?: string;
  job_title?: string;
  skill_category?: string;
  specialization?: string;
  employment_type: EmploymentType;
  region?: Region;
  department: Department;
  team?: Team;
  manager?: StaffProfileSummary;
  approval_authority_level: number;
  olt_domain?: string;
  work_location?: string;
  outage_responsibility?: string;
  mec_responsibility?: string;
  status: StaffStatus;
  notes?: string;
  joined_at?: string;
  end_date?: string;
  created_at: string;
  updated_at: string;
  // Joined from users
  username: string;
  email: string;
  role: Role;
  last_login_at?: string;
  scopes?: UserScope[];
  role_history?: UserRoleHistory[];
}

export interface CreateStaffRequest {
  // Tab 1: Basic Info
  first_name: string;
  last_name: string;
  email: string;
  phone?: string;
  username: string;
  staff_code?: string;
  invite_method: 'email' | 'password';
  temporary_password?: string;
  // Tab 2: Organisation
  department_id: string;
  team_id?: string;
  manager_user_id?: string;
  role_id: string;
  job_title?: string;   // Optional[str] = None on the backend
  employment_type: EmploymentType;
  // Tab 3: Access
  permission_profile?: string;
  scope_level: 'department' | 'team' | 'region' | 'system';
  allowed_dashboards: string[];
  // Tab 4: Operational
  region_id?: string;
  olt_domain?: string;
  project_unit?: string;
  outage_responsibility?: string;
  mec_responsibility?: string;
  approval_authority_level: number;
  work_location?: string;
  specialization?: string;
  notes?: string;
  // Tab 5: Status
  status: StaffStatus;
  joined_at?: string;
  end_date?: string;
}

// ── Tasks ────────────────────────────────────────────────────
export type TaskPriority = 'critical' | 'high' | 'medium' | 'low';
export type TaskStatus =
  | 'new' | 'assigned' | 'in_progress' | 'review' | 'blocked' | 'done' | 'archived';
export type DeadlineBucket =
  | 'pending_approval' | 'completed' | 'overdue' | 'today' | 'this_week' | 'next_week' | 'no_deadline' | 'backlog';
export type CommentType = 'NORMAL' | 'SYSTEM' | 'ACTION' | 'APPROVAL' | 'BLOCKER';
export type ApprovalAction = 'approved' | 'rejected' | 'pending';

export interface TaskDependency {
  id: string;
  task_id: string;
  depends_on_task_id: string;
  depends_on_task?: { id: string; title: string; status: TaskStatus; assignee?: StaffProfileSummary };
  created_at: string;
}

export interface Task {
  id: string;
  title: string;
  description?: string;
  priority: TaskPriority;
  status: TaskStatus;
  previous_state?: string;
  state_changed_at?: string;
  deadline?: string;
  deadline_bucket: DeadlineBucket;
  pipeline_id?: string;
  stage_id?: string;
  department?: Department;
  department_id?: string;
  project_id?: string;
  assignee_user_id?: string;
  assignee?: StaffProfileSummary;
  responsible_user?: StaffProfileSummary;
  created_by: string;
  tags: string[];
  comment_count: number;
  dependencies?: TaskDependency[];
  ticket_number?: string;
  block_reason?: string;
  estimated_hours?: number;
  /** Stored classification (tasks.task_scope; the API always returns it). Shown under Tasks › Internal / External (C.2) */
  task_scope?: 'internal' | 'external';
  created_at: string;
  updated_at: string;
}

export interface TaskComment {
  id: string;
  task_id: string;
  author: StaffProfileSummary;
  body: string;
  type: CommentType;
  mentions: string[];
  parent_id?: string;
  replies?: TaskComment[];
  approval_action?: ApprovalAction;
  is_resolved?: boolean;
  created_at: string;
  updated_at?: string;
}

export interface AddCommentRequest {
  body: string;
  type?: CommentType;
  mentions?: string[];
  parent_id?: string;
}

export interface TransitionRequest {
  to_status: TaskStatus;
  to_stage_id?: string;
  comment?: AddCommentRequest;
}

export interface TaskBoard {
  pending_approval: Task[];
  completed: Task[];
  overdue: Task[];
  today: Task[];
  this_week: Task[];
  next_week: Task[];
  no_deadline: Task[];
  backlog: Task[];
  total: number;
}

export interface TaskStatusBoard {
  new: Task[];
  assigned: Task[];
  in_progress: Task[];
  review: Task[];
  blocked: Task[];
  done: Task[];
  archived: Task[];
  total: number;
}

export interface CreateTaskRequest {
  title: string;
  description?: string;
  priority: TaskPriority;
  status?: TaskStatus;
  deadline?: string;
  department_id?: string;
  project_id?: string;
  assignee_user_id?: string;
  responsible_user_id?: string;
  pipeline_id?: string;
  stage_id?: string;
  dependent_task_ids?: string[];
  tags?: string[];
  estimated_hours?: number;
  task_scope?: 'internal' | 'external';
  source_app?: string;
  archive_refs?: string[];
}

// ── Projects ─────────────────────────────────────────────────
export type ProjectStatus = 'active' | 'completed' | 'paused';
export type ProjectType =
  | 'internal' | 'external' | 'cable_upgrade' | 'olt_installation' | 'procurement'
  | 'infrastructure' | 'software' | 'operations' | 'security';

export interface Project {
  id: string;
  name: string;
  description?: string;
  status: ProjectStatus;
  project_type: ProjectType;
  /** C.3 (DC-28): engineering type or owns a design; computed by the API */
  engineering?: boolean;
  ticket_number?: string;
  /** C.9: identifies the project's devices (FAT-KKO-0001); unique in the organisation while held */
  abbreviation?: string | null;
  /** C.9: freed once all the project's designs were handed over (kept as history) */
  abbreviation_released?: boolean;
  owner_id?: string;
  department_id?: string;
  department?: Department;
  completion_pct: number;
  due_date?: string;
  pipeline_status?: string;
  current_stage_id?: string;
  members?: StaffProfileSummary[];
  task_count?: number;
  completed_task_count?: number;
  created_at: string;
}

// Pipeline types
export interface PipelineTemplateStage {
  id: string;
  templateId: string;
  stageOrder: number;
  stageName: string;
  departmentId: string;
  departmentName: string;
  isRequired: boolean;
  isParallel: boolean;
  parallelGateStageOrder: number | null;
  expectedDurationDays: number | null;
}

export interface PipelineTemplate {
  id: string;
  name: string;
  description: string | null;
  isActive: boolean;
  stages: PipelineTemplateStage[];
  createdAt: string;
}

export type PipelineStageStatus =
  | 'pending'
  | 'active'
  | 'approved'
  | 'pushed_back'
  | 'skipped'
  | 'gate_waiting';

export type PipelineStatus =
  | 'not_started'
  | 'active'
  | 'stalled'
  | 'completed'
  | 'cancelled';

export interface StageComment {
  id: string;
  stageId: string;
  authorUserId: string;
  authorName: string;
  body: string;
  commentType: 'progress' | 'issue' | 'note' | 'approval_note' | 'pushback_reason' | 'gate_confirmation';
  createdAt: string;
  attachments?: Array<{ filename: string; url?: string }>;
}

export interface ProjectPipelineStage {
  id: string;
  projectId: string;
  stageOrder: number;
  stageName: string;
  departmentId: string;
  departmentName: string;
  status: PipelineStageStatus;
  assignedToUserId: string | null;
  enteredAt: string | null;
  exitedAt: string | null;
  pushedBackReason: string | null;
  durationDays: number | null;
  comments: StageComment[];
}

export interface ProjectPipelineResponse {
  projectId: string;
  projectName: string;
  pipelineTemplateId: string;
  pipelineTemplateName: string;
  pipelineStatus: PipelineStatus;
  currentStage: ProjectPipelineStage | null;
  allStages: ProjectPipelineStage[];
  canAdvance: boolean;
  canPushBack: boolean;
}

// ── Outage ────────────────────────────────────────────────────
export type OutageSeverity = 'critical' | 'high' | 'warning' | 'low';
export type OutageStatus = 'active' | 'monitoring' | 'in_resolution' | 'resolved';

export interface OutageIncident {
  id: string;
  reference: string;
  title: string;
  description?: string;
  severity: OutageSeverity;
  status: OutageStatus;
  olt_reference?: string;
  /** Flat id -- the API does not embed the region object. */
  region_id?: string | null;
  source?: string;
  affected_subscribers?: number;
  sla_deadline?: string | null;
  breached_sla?: boolean;
  linked_task_id?: string | null;
  resolved_at?: string | null;
  created_at: string;
}

// ── Onboarding ────────────────────────────────────────────────
export type ApprovalStatus = 'pending' | 'approved' | 'rejected';

export interface OnboardingRequest {
  id: string;
  requested_by: StaffProfileSummary;
  proposed_first_name: string;
  proposed_last_name: string;
  proposed_email: string;
  proposed_role: Role;
  department: Department;
  team?: Team;
  justification?: string;
  approval_status: ApprovalStatus;
  approved_by?: StaffProfileSummary;
  approved_at?: string;
  provisioned_user_id?: string;
  created_at: string;
}

// ── Notifications ─────────────────────────────────────────────
export type NotificationType =
  | 'onboarding_pending'
  | 'onboarding_approved'
  | 'onboarding_rejected'
  | 'outage_critical'
  | 'outage_warning'
  | 'outage_resolved'
  | 'role_changed'
  | 'staff_created'
  | 'staff_deactivated'
  | 'task_assigned'
  | 'task_overdue'
  | 'shift_reassignment_requested'
  | 'shift_reassignment_approved'
  | 'shift_reassignment_rejected'
  | 'shift_reassigned';

export interface Notification {
  id: string;
  type: NotificationType;
  title: string;
  body?: string;
  is_read: boolean;
  action_url?: string;
  created_at: string;
}

// ── Audit ─────────────────────────────────────────────────────
export interface AuditLog {
  id: string;
  actor: StaffProfileSummary;
  action: string;
  target_type: string;
  target_id?: string;
  before_state?: Record<string, unknown>;
  after_state?: Record<string, unknown>;
  ip_address?: string;
  created_at: string;
}

// ── Forms ─────────────────────────────────────────────────────
export type FormFieldType =
  | 'text' | 'textarea' | 'number' | 'dropdown'
  | 'date' | 'phone' | 'email' | 'boolean' | 'file' | 'coordinates';

export type FormContext = 'lead' | 'task' | 'project' | 'onboarding';

export type DependencyOperator = 'eq' | 'neq' | 'gt' | 'lt' | 'contains' | 'is_empty' | 'is_not_empty';
export type DependencyAction  = 'show' | 'hide' | 'require';

export interface FormFieldDependency {
  id:                 string;
  source_field_key:   string;
  target_field_key:   string;
  condition_operator: DependencyOperator;
  condition_value:    string | null;
  action:             DependencyAction;
}

export interface FormField {
  id:               string;
  field_key:        string;
  field_type:       FormFieldType;
  label:            string;
  placeholder?:     string;
  help_text?:       string;
  required:         boolean;
  field_order:      number;
  options?:         Array<{ label: string; value: string }> | null;
  validation_rules?: Record<string, unknown> | null;
  created_at:       string;
}

export interface FormSchema {
  id:           string;
  context:      FormContext;
  version:      number;
  is_published: boolean;
  title:        string;
  description?: string;
  created_by?:  string;
  created_at:   string;
  updated_at:   string;
  fields:       FormField[];
  dependencies: FormFieldDependency[];
}

export interface FormSubmission {
  id:             string;
  schema_id:      string;
  submitted_by?:  string;
  submitted_data: Record<string, unknown>;
  submitted_at:   string;
}

export type FormData = Record<string, unknown>;

// ── Reports ───────────────────────────────────────────────────
export interface ReportSummary {
  staff_added: number;
  staff_departed: number;
  staff_total: number;
  staff_active: number;
  outages_resolved: number;
  avg_mttr_hours: number;
  tasks_completed: number;
  task_completion_rate: number;
  dept_breakdown: { department: string; count: number }[];
  monthly_staff_changes: { month: string; added: number; departed: number }[];
  monthly_mttr: { month: string; hours: number }[];
}


// ============================================================
// MERGED FROM THE FORMER ROOT shared-types/index.ts
//
// The repository previously carried two divergent copies of this
// contract. The root copy was orphaned -- nothing imported it --
// but it held the only definitions for the Infrastructure, Shift,
// SmartOLT, Automation and Pipeline types below. They are merged
// here verbatim; no pre-existing definition in this file was
// changed. The root copy has been deleted.
// ============================================================

export type TaskTriggerType = 'manual' | 'automation' | 'comment' | 'system' | 'dependency';

// ── Pipelines & Stages ─────────────────────────────────────────
export interface Pipeline {
  id: string;
  name: string;
  description?: string;
  stages: Stage[];
  department_id?: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface Stage {
  id: string;
  pipeline_id: string;
  name: string;
  order: number;
  allowed_statuses: TaskStatus[];
  is_terminal: boolean;
  is_entry: boolean;
  created_at: string;
}

// ── Task Dependency & Summary ──────────────────────────────────
export interface TaskSummary {
  id: string;
  title: string;
  status: TaskStatus;
  assignee?: StaffProfileSummary;
}

// ── Automation ────────────────────────────────────────────────
export type AutomationTrigger =
  | 'status_changed'
  | 'deadline_passed'
  | 'dependency_completed'
  | 'comment_added'
  | 'sla_breached';

export type AutomationAction =
  | 'move_to_status'
  | 'move_to_pipeline'
  | 'move_to_stage'
  | 'assign_user'
  | 'notify_user'
  | 'add_system_comment';

export interface AutomationCondition {
  field: string;
  operator: 'eq' | 'neq' | 'lt' | 'gt' | 'contains' | 'is_empty';
  value: unknown;
}

export interface AutomationRule {
  id: string;
  name: string;
  description?: string;
  pipeline_id?: string;
  trigger: AutomationTrigger;
  conditions: AutomationCondition[];
  action: AutomationAction;
  action_params: Record<string, unknown>;
  is_active: boolean;
  created_at: string;
}

// ── Task Audit ────────────────────────────────────────────────
export interface TaskAuditEntry {
  id: string;
  task_id: string;
  actor?: StaffProfileSummary;
  from_status?: TaskStatus;
  to_status?: TaskStatus;
  from_pipeline_id?: string;
  to_pipeline_id?: string;
  from_stage_id?: string;
  to_stage_id?: string;
  trigger_type: TaskTriggerType;
  comment_id?: string;
  note?: string;
  created_at: string;
}

export interface OutageTimelineEntry {
  id: string;
  event_type: string;
  actor_id?: string;
  body: string;
  meta?: Record<string, unknown>;
  created_at: string;
}

export interface SmartOLTConfig {
  id: string;
  api_url: string;
  polling_enabled: boolean;
  polling_interval_secs: number;
  severity_thresholds?: { warning: number; high: number; critical: number };
  has_api_key: boolean;
  has_webhook_secret: boolean;
  updated_at?: string;
}

export interface SmartOLTOltMap {
  id: string;
  smartolt_olt_id: string;
  olt_name?: string;
  region_id?: string;
  latitude?: number;
  longitude?: number;
  is_active: boolean;
  last_synced_at?: string;
}

// ── Infrastructure (S4.1) ──────────────────────────────────────
export interface InfraPort {
  id: string;
  node_id: string;
  port_number: string;
  port_type: string;
  total_capacity: number;
  used_capacity: number;
  utilisation_pct: number;
  status: 'active' | 'down' | string;
  last_synced_at?: string;
  created_at: string;
}

export interface InfraSubscriber {
  id: string;
  customer_id: string;
  site_id?: string;
  node_id?: string;
  port_id?: string;
  service_type: string;
  status: 'active' | 'suspended' | 'churned' | string;
  address?: string;
  latitude?: number;
  longitude?: number;
}

export interface InfraCapacityAlert {
  id: string;
  site_id?: string;
  node_id?: string;
  alert_type: string;
  severity: 'critical' | 'high' | 'warning' | 'low';
  threshold_pct: number;
  current_pct: number;
  message?: string;
  is_resolved: boolean;
  resolved_at?: string;
  linked_task_id?: string;
  created_at: string;
}

export interface InfraMonitoringConfig {
  id: string;
  entity_type: string;
  entity_id: string;
  warn_threshold_pct: number;
  critical_threshold_pct: number;
  check_interval_minutes: number;
  alert_channels: string[];
  assigned_role_level: number;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface InfraAlertRule {
  id: string;
  name: string;
  condition_field: string;
  operator: 'gt' | 'lt' | 'gte' | 'lte' | 'eq';
  threshold_value: number;
  severity: 'critical' | 'high' | 'warning' | 'low';
  action_type: 'notify' | 'create_task' | 'email' | string;
  action_params: Record<string, unknown>;
  is_active: boolean;
  created_at: string;
}

export interface InfraMapSite {
  id: string;
  name: string;
  site_type: string;
  latitude?: number;
  longitude?: number;
  status: string;
  region_id?: string;
  is_monitored: boolean;
  has_alert: boolean;
}

export interface InfraMapNode {
  id: string;
  name: string;
  node_type: string;
  site_id?: string;
  ip_address?: string;
  status: string;
  utilisation: { used: number; total: number; pct: number };
  has_alert: boolean;
}

export interface InfraMapRoute {
  id: string;
  from_node_id: string;
  to_node_id: string;
  cable_type?: string;
  status: string;
  length_km?: number;
  capacity_gbps?: number;
}

export interface InfraMapCabinet {
  id: string;
  cabinet_id: string;
  latitude: number;
  longitude: number;
  capacity: number;
  number_tray?: number;
  custom_data?: Record<string, unknown>;
}

export interface InfraMapOLT {
  id: string;
  name: string;
  latitude: number;
  longitude: number;
  location_description?: string;
  number_of_odf?: number;
  custom_data?: Record<string, unknown>;
}

export interface InfraMapSplitter {
  id: string;
  box_id: string;
  latitude: number;
  longitude: number;
  splitter_level: string;
  splitter_type: string;
  input_ports: number;
  output_ports: number;
  number_customer?: number;
  /** Topology for path trace — upstream splitter and cabinet (null if not linked) */
  parent_splitter_id?: string | null;
  cabinet_id?: string | null;
  custom_data?: Record<string, unknown>;
}

export interface InfraMapData {
  sites: InfraMapSite[];
  nodes: InfraMapNode[];
  routes: InfraMapRoute[];
  cabinets: InfraMapCabinet[];
  olts: InfraMapOLT[];
  splitters: InfraMapSplitter[];
}

export interface InfraUtilisationPoint {
  site_id: string;
  name: string;
  latitude?: number;
  longitude?: number;
  used: number;
  total: number;
  utilisation_pct: number;
}

// ── Shifts ─────────────────────────────────────────────────────
export interface Shift {
  id: string;
  name: string;
  shift_type: 'day' | 'night' | 'oncall' | string;
  start_time: string;
  end_time: string;
  color: string;
  created_at?: string;
}

export interface ShiftAssignment {
  id: string;
  shift_id: string;
  user_id: string;
  date: string;
  status: 'scheduled' | 'confirmed' | 'cancelled' | 'swapped';
  notes?: string;
  shift?: Shift;
  user?: { id: string; name: string; email: string };
  created_at?: string;
}

export interface ShiftSwapRequest {
  id: string;
  from_assignment_id: string;
  to_user_id: string;
  reason?: string;
  status: 'pending' | 'approved' | 'rejected';
  responded_by?: string;
  responded_at?: string;
  created_at?: string;
}

export interface ShiftReassignmentRequest {
  id: string;
  assignment_id: string;
  requester_id: string;
  requester_name: string;
  requester_email: string;
  current_assignee_id: string;
  reason: string;
  status: 'pending' | 'approved' | 'rejected';
  review_reason?: string | null;
  new_assignee_id?: string | null;
  shift_name: string;
  shift_color?: string | null;
  date: string;
  start_time: string;
  end_time: string;
  created_at?: string | null;
  reviewed_at?: string | null;
}

// ── Outage Notification Rules ──────────────────────────────────
export interface OutageNotificationRule {
  id: string;
  name: string;
  min_severity: 'critical' | 'high' | 'warning' | 'low';
  min_subscribers: number;
  channels: ('sms' | 'email' | 'whatsapp')[];
  message_template?: string;
  is_auto: boolean;
  is_active: boolean;
  created_at?: string;
}

// ── Command Center trends (GET /reports/trends) ────────────────
export type TrendMetric =
  | 'outages_opened' | 'outages_resolved' | 'mttr_hours'
  | 'tasks_created'  | 'tasks_completed'  | 'customers_added'
  | 'node_availability_pct' | 'port_utilisation_pct';

export type TrendBucket = 'hour' | 'day' | 'week';

export interface TrendPoint {
  /** Bucket start, ISO 8601 UTC */
  t: string;
  /** null = no data for this bucket (ratios/averages); counts are zero-filled */
  value: number | null;
}

export interface TrendSeries {
  metric:   TrendMetric;
  unit:     'count' | 'hours' | 'percent';
  bucket:   TrendBucket;
  days:     number;
  points:   TrendPoint[];
  /** false when the window holds no real data — render an empty state, not a flat line */
  has_data: boolean;
  /** Present for outages_opened: per-severity counts aligned to `points` */
  breakdown_by?: 'severity';
  breakdown?:    Record<string, number[]>;
}

// ── Network GIS (Phase 1) ──────────────────────────────────────
// Mirrors backend app/modules/network/{lifecycle,asset_types,schemas}.py
// and app/modules/gis/layer_registry.py field for field. Change both sides
// together. Geometry is GeoJSON in EPSG:4326, coordinates [lng, lat].

export type NetLifecycleStatus =
  | 'DRAFT' | 'PLANNED' | 'DESIGNED' | 'UNDER_REVIEW' | 'APPROVED'
  | 'CONSTRUCTION' | 'INSTALLED' | 'TESTING' | 'VERIFIED'
  | 'ACTIVE' | 'FAULTY' | 'RETIRED' | 'REJECTED';

export type NetAssetType =
  | 'POP' | 'SITE' | 'OLT' | 'ROOM' | 'RACK' | 'ROUTER' | 'SWITCH' | 'WDM' | 'ODF'
  | 'CABINET' | 'FDT' | 'FAT' | 'SPLITTER' | 'CLOSURE' | 'ENCLOSURE'
  | 'POLE' | 'MANHOLE' | 'HANDHOLE'
  | 'ONU' | 'CUSTOMER_ENDPOINT';

export type NetCableCategory =
  | 'FEEDER' | 'PICKUP' | 'CLOSURE_FDT' | 'DISTRIBUTION' | 'BOX_TO_BOX' | 'DROP' | 'INTERNAL';

export type NetTier = 'core' | 'distribution' | 'civil' | 'customer';
export type NetCreationMethod = 'AUTO' | 'MANUAL' | 'IMPORTED' | 'FIELD';

/** GET /network/search, GET /network/assets items */
export interface NetAssetSummary {
  id:               string;
  asset_code:       string;
  asset_type:       NetAssetType;
  name:             string | null;
  lifecycle_status: NetLifecycleStatus;
  lng:              number;
  lat:              number;
  cabinet?: {
    project: string | null;
    design: number | null;
    installed: number | null;
    occupied: number | null;
    available: number | null;
    utilization: number | null;
    updated_at: string;
  } | null;
}

export interface NetAssetRef {
  id:         string;
  asset_code: string;
  asset_type: NetAssetType;
  name:       string | null;
}

/** GET/PATCH/POST /network/assets/{id} */
export interface NetAsset {
  id:                  string;
  asset_code:          string;
  asset_type:          NetAssetType;
  name:                string | null;
  description:         string | null;
  lifecycle_status:    NetLifecycleStatus;
  creation_method:     NetCreationMethod;
  geometry:            { type: 'Point'; coordinates: [number, number] } | { type: string; coordinates: unknown };
  lng:                 number;
  lat:                 number;
  attributes:          Record<string, unknown>;
  capacity:            number | null;
  used_capacity:       number | null;
  parent:              NetAssetRef | null;
  children_count:      number;
  project_id:          string | null;
  design_id:           string | null;
  lineage_id:          string;
  source_table:        string | null;
  /** C.9: the code it had in its design, when the on-site id replaced it */
  proposed_code?:      string | null;
  allowed_transitions: NetLifecycleStatus[];
  created_at:          string;
  updated_at:          string;
}

export interface NetAssetPage {
  items:       NetAssetSummary[];
  total:       number;
  page:        number;
  size:        number;
  total_pages: number;
}

/** POST /network/assets/sync-uploaded */
export interface NetBackfillResult {
  mirrored: Record<'olts' | 'cabinets' | 'splitter_boxes', number>;
  skipped:  { source_table: string; asset_code: string }[];
}

export interface GisLayer {
  key:          NetAssetType | NetCableCategory;
  label:        string;
  kind:         'asset' | 'cable';
  tier:         NetTier | 'cables';
  min_zoom:     number;
  count:        number;
  source_layer: string;
}

export interface GisLayerGroup {
  key:    NetTier | 'cables';
  label:  string;
  kind:   'asset' | 'cable';
  layers: GisLayer[];
}

/** GET /gis/layers */
export interface GisLayerRegistry {
  /** Changes on every live-network write; part of the tile URL */
  revision: string;
  tiles: {
    group:         string;
    /** Relative to the API base URL */
    url_template:  string;
    min_zoom:      number;
    max_zoom:      number;
    /** ducts: chunk 5.2 (a server older than that sends none) */
    source_layers: { assets: string; cables: string; ducts?: string };
    ducts_min_zoom?: number;
  };
  contained_min_zoom: number;
  live_states:        NetLifecycleStatus[];
  lifecycle_states:   NetLifecycleStatus[];
  groups:             GisLayerGroup[];
}

/** GET /gis/bounds — bbox is [minLng, minLat, maxLng, maxLat], null when empty */
export interface GisBounds {
  bbox:          [number, number, number, number] | null;
  feature_count: number;
}

// ── Network GIS (Phase 2) — catalogue, cables, uploads ─────────
// Mirrors app/modules/network/{catalogue,attributes,schemas}.py and
// GET /infrastructure/upload-types.

export type NetFieldKind = 'text' | 'int' | 'number' | 'bool' | 'enum';

export interface NetFieldSpec {
  key:     string;
  label:   string;
  kind:    NetFieldKind;
  unit:    string | null;
  options: string[];
  min:     number | null;
  help:    string | null;
}

export interface NetCatalogueAssetType {
  code:           NetAssetType;
  label:          string;
  tier:           NetTier;
  min_zoom:       number;
  code_prefix:    string;
  code_example:   string;
  /** What `capacity` counts for this type; null = not used */
  capacity_label: string | null;
  attributes:     NetFieldSpec[];
}

export interface NetCatalogueCableCategory {
  code:         NetCableCategory;
  label:        string;
  min_zoom:     number;
  code_prefix:  string;
  code_example: string;
  attributes:   NetFieldSpec[];
}

export type NetRouteMethod = 'ROAD_GRAPH' | 'MANUAL_GEOMETRY' | 'IMPORTED' | 'DIRECT';

/** GET /network/catalogue */
export interface NetCatalogue {
  tiers:              { key: NetTier; label: string }[];
  asset_types:        NetCatalogueAssetType[];
  cable_categories:   NetCatalogueCableCategory[];
  lifecycle_states:   NetLifecycleStatus[];
  live_states:        NetLifecycleStatus[];
  transitions:        Record<NetLifecycleStatus, NetLifecycleStatus[]>;
  creation_methods:   NetCreationMethod[];
  route_methods:      NetRouteMethod[];
  installation_types: string[];
  connection_types:   NetConnectionType[];
  connection_cascade?: NetAssetType[];
  fiber_statuses:     NetFibreStatus[];
  utilisation_thresholds: { warning: number; critical: number };
}

/** GET /network/cables items */
export interface NetCableSummary {
  id:               string;
  asset_code:       string;
  cable_category:   NetCableCategory;
  name:             string | null;
  lifecycle_status: NetLifecycleStatus;
  length_m:         number | null;
  fiber_count:      number | null;
}

/** GET/PATCH /network/cables/{id} */
export interface NetCable {
  id:                  string;
  asset_code:          string;
  cable_category:      NetCableCategory;
  name:                string | null;
  description:         string | null;
  lifecycle_status:    NetLifecycleStatus;
  creation_method:     NetCreationMethod;
  route_method:        NetRouteMethod;
  installation_type:   string | null;
  fiber_count:         number | null;
  /** Metres, computed by the database from the geometry */
  length_m:            number | null;
  geometry:            { type: 'LineString'; coordinates: [number, number][] };
  midpoint:            [number, number];
  /** [minLng, minLat, maxLng, maxLat] */
  bbox:                [number, number, number, number];
  source:              NetAssetRef | null;
  dest:                NetAssetRef | null;
  attributes:          Record<string, unknown>;
  project_id:          string | null;
  design_id:           string | null;
  lineage_id:          string;
  source_table:        string | null;
  allowed_transitions: NetLifecycleStatus[];
  created_at:          string;
  updated_at:          string;
}

export interface NetCablePage {
  items:       NetCableSummary[];
  total:       number;
  page:        number;
  size:        number;
  total_pages: number;
}

/** GET /infrastructure/upload-types */
export interface UploadTypeSpec {
  key:              string;
  label:            string;
  description:      string;
  /** register = the original OLT / cabinet / splitter tables; network = net_* */
  group:            'register' | 'network';
  kind:             'asset' | 'cable';
  asset_type:       string | null;
  formats:          ('xlsx' | 'geojson')[];
  required_columns: string[];
  optional_columns: string[];
  geojson_geometry: 'Point' | 'LineString' | null;
}

// ── Network GIS (Phase 3) — topology, trace, utilisation, fibres ─
// Mirrors app/modules/network/{schemas,topology}.py.

export type NetConnectionType = 'FEED' | 'SPLIT' | 'SPLICE' | 'PATCH' | 'DROP' | 'UPLINK';

export interface NetConnectionSelection {
  source_asset_id: string;
  dest_asset_id: string;
  cable_id?: string;
}

export interface NetEndpointAssignment {
  port_id?: string;
  patch_port_id?: string;
  tray_id?: string;
  position_no?: number;
  splice_cable_id?: string;
  splice_fiber_no?: number;
  preconnectorized?: boolean;
}

export interface NetCoreAssignment {
  fiber_no: number;
  source: NetEndpointAssignment;
  destination: NetEndpointAssignment;
}

export interface NetConnectionConfirmation extends NetConnectionSelection {
  operation_id: string;
  connection_type: NetConnectionType;
  assignments: NetCoreAssignment[];
  confirmed: true;
}

export interface NetConnectionPreviewRequest extends NetConnectionSelection {
  fiber_nos?: number[];
  preferred_source_tray?: string;
  preferred_destination_tray?: string;
}

export interface NetConnectionInventory {
  asset_code: string;
  asset_type: NetAssetType;
  ports: (NetPortList['ports'][number] & { eligible: boolean; reason: string | null })[];
  trays: { id: string; no: number; capacity: number; positions: number[] }[];
  continuations: NetPortList['cables'];
}

export interface NetConnectionPreview {
  source: NetConnectionInventory;
  destination: NetConnectionInventory;
  cores: (Omit<NetFibreRef, 'cable_id' | 'cable_code' | 'side' | 'label'> & {
    tube_colour_hex: string;
    state: 'used' | 'reserved' | 'available' | 'unavailable'; reason: string | null;
    ends: Partial<Record<'A' | 'B', string | null>>; reusable: boolean;
  })[];
  usage: { total: number; used: number; reserved: number; available: number; unavailable: number } | null;
  cable_required: boolean;
  default_category: NetCableCategory | null;
  cable_problem: string | null;
  cable_link_type: NetConnectionType | null;
  cable_endpoints: { source: string | null; destination: string | null } | null;
  proposals: { fiber_no: number; source: NetTrayPosition | null; destination: NetTrayPosition | null;
    source_port_id: string | null; destination_port_id: string | null }[];
}

export interface NetTrayPosition { tray_id: string; tray_no: number; position_no: number }

export interface NetCableRef {
  id:             string;
  asset_code:     string;
  cable_category: NetCableCategory;
  length_m:       number | null;
}

/** One side of an asset's connections; `peer` is the asset at the other end. */
export interface NetConnection {
  id:               string;
  connection_type:  NetConnectionType;
  lifecycle_status: NetLifecycleStatus;
  /** Where a derived link comes from ('net_cables', 'attr:…'); null = made by hand */
  derived_from:     string | null;
  peer:             NetAssetRef;
  via_cable:        NetCableRef | null;
}

/** GET /network/assets/{id}/connections — upstream feeds this asset, downstream is fed by it */
export interface NetAssetConnections {
  upstream:   NetConnection[];
  downstream: NetConnection[];
}

export interface NetTraceAsset {
  id:               string;
  asset_code:       string;
  asset_type:       NetAssetType;
  name:             string | null;
  lifecycle_status: NetLifecycleStatus;
  lng:              number;
  lat:              number;
}

export interface NetTraceHop {
  asset:           NetTraceAsset;
  depth:           number;
  from_id:         string | null;
  connection_type: NetConnectionType | null;
  via_cable:       NetCableRef | null;
}

export type NetPortTraceDirection = 'upstream' | 'downstream';

/** GET /network/assets/{id}/trace */
export interface NetTrace {
  direction:      NetTraceDirection;
  start_id:       string;
  hops:           NetTraceHop[];
  /** upstream: asset ids start → root along one path; downstream: [] */
  path_ids:       string[];
  root:           NetTraceAsset | null;
  reached_root:   boolean;
  path_length_m:  number | null;
  counts_by_type: Partial<Record<NetAssetType, number>>;
  customers:      number;
  truncated:      boolean;
  geometry:       { type: 'FeatureCollection'; features: unknown[] };
}

export type NetUtilisationState = 'ok' | 'warning' | 'critical' | 'full' | 'unknown';
export type NetUtilisationBasis = 'ports' | 'fat_ports' | 'connections' | 'recorded' | 'none';

/** GET /network/assets/{id}/utilisation */
// ── Containment and support (chunk 5.2, DC-43): recorded, never inferred ──

export interface NetRelationRef { id: string; code: string; type: string }

/** GET /network/assets/{id}/support */
export interface NetAssetSupport {
  mounted_on: NetRelationRef | null;
  carries:    (NetRelationRef & { live: boolean })[];
  /** live ducts that end at this structure */
  ducts:      { id: string; code: string; side: 'from' | 'to' }[];
}

/** GET /network/cables/{id}/ducts: the ducts a cable runs through, in order */
export interface NetCableDuct {
  seq: number; subduct: number | null; duct_id: string; code: string; size_mm: number | null;
  subduct_count: number; status: NetLifecycleStatus; live: boolean;
}

/** GET /network/ducts/{id} */
export interface NetDuct {
  id: string; code: string; name: string | null; size_mm: number | null; subduct_count: number;
  ownership: 'OWNED' | 'LEASED' | 'SHARED' | null; status: NetLifecycleStatus; length_m: number | null;
  created_at: string; updated_at: string; bbox: [number, number, number, number];
  from: NetRelationRef | null; to: NetRelationRef | null;
  cables: { id: string; code: string; category: string; fibres: number | null; subduct: number | null; live: boolean }[];
}

/** GET /network/ducts?q= */
export interface NetDuctHit { id: string; code: string; size_mm: number | null; subduct_count: number }

// ── Fibre and port paths (chunk 5.3) ──

export interface NetFibreRef {
  cable_id: string; cable_code: string; side: 'A' | 'B'; fiber_no: number; colour: string; colour_hex: string;
  tube_no: number; tube_colour: string; tube_group?: number; position?: number; label: string;
}

export interface NetCabinetConfiguration {
  mode: 'standard' | 'custom';
  connector: 'SC' | 'LC';
  polish: 'APC' | 'UPC';
  arrangement?: 'separate' | 'integrated';
  adapter?: 'simplex' | 'duplex';
  adapters_per_tray?: number;
  termination_trays?: number;
  splice_capacity?: 12 | 24 | 48;
  distribution_trays?: number;
  additional_trays?: number;
}

export interface NetCabinetInventory {
  design_capacity: number | null;
  installed: number | null; termination_trays: number | null; adapters: number | null;
  available: number; occupied: number; reserved: number; allocated: number; faulty: number;
  terminated: number; patched: number; uninstalled: number | null;
  splice_capacity: number; splice_occupied: number; recorded_utilisation: number | null;
}

/** GET /network/assets/{id}/ports */
export interface NetPortList {
  ports: { id: string; label: string; no: number | null; type: string; direction: 'IN' | 'OUT' | 'BIDI'; status: string;
           tray_label?: string | null; adapter_label?: string | null; adapter_position?: string | null;
           upstream_fibre?: NetFibreRef | null; downstream_fibre?: NetFibreRef | null;
           inventory_state?: 'Available' | 'Occupied' | 'Reserved' | 'Allocated' | 'Faulty';
           fibre: NetFibreRef | null; patch?: { port_id: string; label: string } | null; connector?: string | null }[];
  /** cables that end at this device or at one it is housed in: what can be connected to its ports */
  cables: { id: string; code: string; fiber_count: number | null }[];
  cabinet?: {
    inventory?: NetCabinetInventory;
    configuration?: (NetCabinetConfiguration & {
      total_adapters: number; total_positions: number; installed_ports: number; spare_positions: number;
      ports_per_tray: number; ports_per_adapter: number; splice_trays: number; physical_trays: number;
    }) | null;
    design_capacity: number | null;
    module_size: number | null;
    layout_recorded?: boolean;
    modules: { label: string; occupied?: number; positions: { id: string; label: string; no: number }[];
      adapters?: { label: string; port_position_ids: string[] }[] }[];
  };
}

/** GET /network/assets/{id}/splices */
export interface NetSpliceList {
  splices: { id: string; loss_db: number | null; note: string | null; ends: NetFibreRef[];
    tray_id?: string | null; position_no?: number | null }[];
  cables:  { id: string; code: string; fiber_count: number | null }[];
  trays?: { id: string; no: number; capacity: number; occupied: number; label?: string; termination_tray_label?: string | null;
    terminations?: { position_no: number; port_id: string; port_label: string; fibre: NetFibreRef }[];
  }[];
}

export type NetPathHop =
  | { kind: 'port'; asset_id: string; asset_code: string; asset_type: string; port_id: string; port: string; port_type: string;
      tray_no?: number; position_no?: number }
  | ({ kind: 'fibre'; cable_id: string; cable_code: string; from_side: 'A' | 'B'; to: string | null } & Omit<NetFibreRef, 'cable_id' | 'cable_code' | 'side'>)
  | { kind: 'splice'; asset_code: string; splice_id: string; loss_db: number | null; tray_no?: number | null; position_no?: number | null }
  | { kind: 'splitter'; asset_code: string; detail: string }
  | { kind: 'patch'; asset_code: string; patch_id: string }
  | { kind: 'open' | 'free' | 'loop' | 'limit'; detail: string };

export type NetTraceDirection = 'upstream' | 'downstream';

/** GET /network/ports/{id}/path: every path from a port, hop by hop */
export interface NetPortPath {
  port_id: string | null;
  start_core?: { cable_id: string; fiber_no: number } | null;
  trace_id?: string;
  direction?: NetPortTraceDirection | null;
  completion?: 'complete' | 'partial' | 'disconnected' | 'invalid_topology';
  routes?: Record<string, GeoJSON.LineString | GeoJSON.MultiLineString>;
  paths: NetPathHop[][];
  complete: boolean;
  loss_db: number[];
}

// ── Capacity measures and reservations (chunk 5.4) ──

export type NetCapacityMeasureKey = 'design' | 'installed' | 'reserved' | 'allocated' | 'observed';
/** GET /network/{assets|cables}/{id}/capacity: five measures, each with where it comes from */
export interface NetCapacity {
  cabinet_inventory?: NetCabinetInventory;
  unit: 'ports' | 'fibres';
  measures: { measure: NetCapacityMeasureKey; value: number | null; source: string; kind?: string; observed_at?: string }[];
}

/** An active reservation / allocation of a port or a fibre */
export interface NetClaim {
  id: string; kind: 'RESERVED' | 'ALLOCATED'; owner: string; purpose: string | null; expires_at: string | null;
  source: string; by: string | null; at: string;
}

export type NetClaimTarget = { port_id: string } | { cable_id: string; fiber_no: number };

// ── Maintenance change sets (chunk 5.5, DC-44..46) ──

export type NetChangeKind = 'MOVE' | 'STATUS' | 'CAPACITY' | 'TYPE' | 'RETIRE';
export type NetChangeSetStatus = 'DRAFT' | 'SUBMITTED' | 'APPROVED' | 'PUBLISHED' | 'REJECTED' | 'WITHDRAWN';

export interface NetChangeSetSummary {
  id: string; status: NetChangeSetStatus; title: string; ticket: string | null; author: string | null;
  created_at: string; items: number;
}

export interface NetChangeItem {
  id: string; kind: NetChangeKind; target: 'asset' | 'cable'; target_id: string; code: string; type: string;
  state: NetLifecycleStatus; proposed: Record<string, unknown>; reason: string; by: string | null;
  /** the record changed since this was proposed: publishing would be refused */
  stale: boolean;
}

export interface NetChangeSet {
  id: string; status: NetChangeSetStatus; title: string; task_id: string; ticket: string | null; task_title: string;
  author: string | null; author_id: string | null; created_at: string;
  submitted: { by: string | null; at: string } | null;
  decided: { by: string | null; at: string; note: string | null } | null;
  published: { by: string | null; at: string; result: unknown } | null;
  items: NetChangeItem[];
}

/** One step in a live asset's or cable's life (chunk 5.1): GET /network/{assets|cables}/{id}/timeline */
export type NetTimelineKind =
  | 'designed' | 'released' | 'installed' | 'tested' | 'defect' | 'field_change' | 'verified' | 'accepted'
  | 'handover' | 'maintenance' | 'edit';

export interface NetTimelineEvent {
  at:              string | null;
  kind:            NetTimelineKind;
  title:           string;
  actor:           string | null;
  detail:          string | null;
  design_id?:      string;
  project_id?:     string;
  package_id?:     string;
  package_number?: string;
  batch_id?:       string;
}

export interface NetTimeline {
  kind:   'asset' | 'cable' | 'duct';
  id:     string;
  code:   string;
  type:   string;
  status: string;
  live:   boolean;
  events: NetTimelineEvent[];
}

export interface NetUtilisation {
  capacity:       number | null;
  used:           number | null;
  available:      number | null;
  pct:            number | null;
  state:          NetUtilisationState;
  basis:          NetUtilisationBasis;
  capacity_label: string | null;
}

export type NetFibreStatus = 'FREE' | 'USED' | 'RESERVED' | 'FAULTY' | 'DARK';

/** GET /network/cables/{id}/fibers (TIA-598 colours) */
export interface NetFibre {
  fiber_no:        number;
  tube_no:         number;
  tube_group?:     number;
  position:        number;
  colour:          string;
  colour_hex:      string;
  tube_colour:     string;
  tube_colour_hex: string;
  status:          NetFibreStatus;
  recorded:        boolean;
  ends?:           { side: 'A' | 'B'; asset_code: string; port: string | null }[];
}

// ── Network GIS (Phase 4) — designs ────────────────────────────
// Mirrors app/modules/design/{schemas,service,boq_service,validation_service}.py.

export type DesignStatus =
  | 'DRAFT' | 'GENERATED' | 'MODIFIED' | 'VALIDATING' | 'UNDER_REVIEW' | 'APPROVED'
  | 'REJECTED' | 'SUPERSEDED' | 'DEPLOYED';

export type DesignInputLayerKey = 'road' | 'homepass' | 'pole' | 'building' | 'pickup' | 'existing_structure'
  | 'handhole' | 'manhole';

export interface DesignVersionRef {
  id:              string;
  version_no:      number;
  label:           string | null;
  creation_method: string;
  created_at:      string;
}

/** GET /designs/{id}, GET /projects/{id}/designs items */
export type DesignMethod = 'auto' | 'manual';

export interface Design {
  id:              string;
  project_id:      string;
  project_name:    string | null;
  name:            string;
  description:     string | null;
  status:          DesignStatus;
  boundary:        { type: 'MultiPolygon'; coordinates: unknown } | null;
  /** [minLng, minLat, maxLng, maxLat] of boundary, inputs and working set */
  bbox:            [number, number, number, number] | null;
  engine_config:   Record<string, unknown>;
  current_version: DesignVersionRef | null;
  /** Effective method. Legacy designs infer it from the version history. */
  method?:         DesignMethod;
  selected_method?: DesignMethod | null;
  input_counts:    Record<DesignInputLayerKey, number>;
  created_at:      string;
  updated_at:      string;
}

/** GET /designs/{id}/inputs items */
export interface DesignInputLayer {
  layer_key:     DesignInputLayerKey;
  label:         string;
  feature_count: number;
  last_upload:   { filename: string | null; uploaded_at: string; mode: 'replace' | 'append'; feature_count: number } | null;
}

/** POST /designs/{id}/inputs/{layer} — nothing is written when rejected */
export interface DesignInputUploadResult {
  status:        'saved' | 'rejected';
  layer_key:     DesignInputLayerKey;
  feature_count: number;
  errors:        { row: number; field: string; error: string }[];
  warnings:      string[];
  upload_id:     string | null;
}

/** GET /designs/{id}/summary */
export interface DesignSummary {
  homepasses:   number;
  customers:    number;
  fdt:          number;
  fat:          number;
  splitters:    number;
  closures:     number;
  poles:        number;
  cable_km:     number;
  errors:       number;
  warnings:     number;
  validated_at: string | null;
}

/** Infrastructure already standing (reused live assets, surveyed existing poles): listed, never bought (chunk 1.4) */
export type DesignBoqGroup = 'Devices' | 'Cable' | 'Existing, not purchased' | 'To be retired';

export interface DesignBoqQuantity {
  group:        DesignBoqGroup;
  /** false for infrastructure that already stands */
  purchase?:    boolean;
  item:         string;
  code:         string;
  quantity:     number;
  unit:         'each' | 'm';
  pieces?:      number;
  fiber_count?: number | null;
}

/** GET /designs/{id}/boq — streets are the FTTx engine's own BOQ rows */
export interface DesignBoq {
  quantities:           DesignBoqQuantity[];
  streets:              Record<string, string | number | null>[];
  street_boq_available: boolean;
  notes:                string[];
  engine_findings:      { severity: string; category: string; message: string }[];
}

export type DesignIssueSeverity = 'ERROR' | 'WARNING' | 'INFO';

export interface DesignIssue {
  id:         string;
  severity:   DesignIssueSeverity;
  code:       string;
  rule:       string | null;
  message:    string;
  asset_id:   string | null;
  cable_id:   string | null;
  geometry:   { type: string; coordinates: unknown } | null;
  metadata:   Record<string, unknown>;
  created_at: string;
}

/** POST /designs/{id}/validate, GET /designs/{id}/validation */
export interface DesignValidation {
  issues:  DesignIssue[];
  summary: { errors: number; warnings: number; info: number; validated_at?: string };
  /** Phase 5: the FTTx engine's own findings, for an auto-designed version */
  engine_findings?: { severity: string; category: string; message: string }[];
}

/** POST /designs/{id}/route */
export interface DesignRoute {
  geometry:        { type: 'LineString'; coordinates: [number, number][] };
  length_m:        number;
  straight_line_m: number;
  route_method:    'ROAD_GRAPH';
  from_code:       string | null;
  to_code:         string | null;
}

// ── Network GIS (Phase 5) — auto design ───────────────────────
// Mirrors app/modules/design/auto_design.py.

export type DesignRunStatus = 'draft' | 'layers_pending' | 'ready' | 'queued' | 'running' | 'cancelling' | 'completed' | 'failed' | 'cancelled';

/** result_summary.design once a run's output is in the design */
export interface DesignRunApplied {
  version_no: number;
  counts:     Record<string, number>;
  warnings:   string[];
  validation: { errors: number; warnings: number; info: number; validated_at?: string };
}

/** GET /designs/{id}/generate/status (null: never run); POST …/generate adds notes */
export interface DesignGenerateStatus {
  run_id:           string;
  status:           DesignRunStatus;
  progress_pct:     number;
  progress_message: string | null;
  error_message:    string | null;
  result_summary:   (Record<string, unknown> & { design?: DesignRunApplied; fdt_count?: number; fat_count?: number }) | null;
  design_version:   { id: string; version_no: number } | null;
  created_at:       string | null;
  started_at:       string | null;
  completed_at:     string | null;
  /** Only on POST: what the input adapter left out or added */
  notes?:           string[];
}

/** GET /designs/{id}/importable-runs */
export interface ImportableRun {
  id:                string;
  name:              string | null;
  completed_at:      string | null;
  from_this_design:  boolean;
  fdt_count:         number | null;
  fat_count:         number | null;
  homepass_count:    number | null;
  deployment_type:   string | null;
  pon_architecture:  string | null;
}

/** POST /designs/{id}/import-run */
export interface DesignImportResult extends DesignRunApplied {
  inputs_copied: string[];
}

/** The engine's own findings from the run that produced the current version */
export interface EngineFinding { severity: string; category: string; message: string }

// ── Network GIS (Phase 6) — manual design ─────────────────────
// Mirrors app/modules/design/{operations,snap}.py.

export type DesignOpKind =
  | 'ADD_ASSET' | 'MOVE_ASSET' | 'DELETE_ASSET' | 'UPDATE_ATTRS' | 'DRAW_CABLE' | 'DELETE_CABLE'
  | 'EDIT_CABLE_GEOM' | 'SPLIT_CABLE' | 'SET_CABLE_END' | 'CONNECT' | 'DISCONNECT'
  | 'REUSE_ASSET' | 'RELEASE_ASSET' | 'MODIFY_ASSET' | 'RETIRE_ASSET'
  | 'ADD_DUCT' | 'EDIT_DUCT_GEOM' | 'DELETE_DUCT' | 'ROUTE_IN_DUCTS' | 'MOUNT' | 'UNMOUNT' | 'HOUSE';      // chunk 5.2

/** One end of a drawn / extended cable */
export type DesignCableEnd = { asset_id: string } | { lng: number; lat: number };

/** POST /designs/{id}/operations — op plus its own fields (see operations.py) */
export type DesignOperationBody = { op: DesignOpKind } & Record<string, unknown>;

/** A live asset the design reuses instead of creating (chunk 1.4/1.5b): nothing is built or bought for it */
export interface DesignReuse {
  asset_id: string; asset_code: string; asset_type: NetAssetType; lifecycle_status: NetLifecycleStatus;
  match_method: 'ENGINE_EXISTING_STRUCTURE' | 'MANUAL'; match_distance_m: number | null;
}

/** What a design does with a live asset (design_asset_refs, chunk 1.5c). Applied to the live row at handover. */
export type DesignAssetChangeKind = 'REUSE' | 'MODIFY' | 'RETIRE';

/** Fields a MODIFY may propose (operations.py MODIFIABLE) */
export interface DesignAssetFields {
  name?: string | null; description?: string | null; capacity?: number | null; attributes?: Record<string, unknown>;
}

/** GET /designs/{id}/asset-changes */
export interface DesignAssetChange extends DesignReuse {
  change_kind:     DesignAssetChangeKind;
  /** MODIFY: only the fields that change (attributes are merged) */
  proposed:        DesignAssetFields | null;
  reason:          string | null;
  /** The live asset's updated_at when proposed; a later live change makes the proposal stale */
  base_updated_at: string | null;
  /** The live values now */
  current:         { name: string | null; description: string | null; capacity: number | null; attributes: Record<string, unknown> };
}

export interface DesignOpHistory {
  can_undo:   boolean;
  can_redo:   boolean;
  undo_label: string | null;
  redo_label: string | null;
  applied:    number;
}

/** A cable recalculated after its device moved (Phase 7) */
export interface DesignRerouted {
  id: string; code: string; category: string; route_method: string; before_m: number; after_m: number; note?: string;
}

/** A BOQ line an edit changed (Phase 7) */
export interface DesignBoqChange {
  item: string; code: string; unit: 'each' | 'm'; group: DesignBoqGroup; before: number; after: number; change: number;
}

/** What an edit changed: the client patches its cache from this (Phase 7) */
export interface DesignDelta {
  boq:      DesignBoqChange[];
  issues:   { new: { severity: string; code: string; message: string }[]; resolved: { severity: string; code: string; message: string }[] };
  features: GeoJSON.Feature[];
  removed:  { assets: string[]; cables: string[]; ducts?: string[] };     // ducts: chunk 5.2
}

/** Every operation, undo and redo answers with this */
export interface DesignOpResult {
  operation: { seq: number; op: string; label: string; asset_id?: string | null; cable_id?: string;
               asset_code?: string; length_m?: number; route_method?: string; cables_followed?: number; removed_cables?: number;
               rerouted?: DesignRerouted[] };
  history:    DesignOpHistory;
  summary:    DesignSummary;
  validation: { errors: number; warnings: number; info: number; validated_at?: string };
  delta:      DesignDelta;
}

/** GET /designs/{id}/operations */
export interface DesignOpLog extends DesignOpHistory {
  operations: { seq: number; op: string; label: string; created_at: string; undone: boolean }[];
}

export type DesignSnapKind = 'asset' | 'pole_input' | 'homepass' | 'pickup' | 'live_asset' | 'vertex' | 'road' | 'boundary';

export interface DesignSnapCandidate {
  kind: DesignSnapKind; id: string; code: string; sub: string; lng: number; lat: number; distance_m: number;
}

/** POST /designs/{id}/snap */
export type DesignSnap =
  | ({ snapped: true; candidates: DesignSnapCandidate[] } & DesignSnapCandidate)
  | { snapped: false; lng: number; lat: number; kind: null; candidates: [] };

// ── Network GIS (Phase 8) — versions and audit ───────────────
// Mirrors app/modules/design/{versions,audit}.py.

/** GET /designs/{id}/versions items (newest first) */
export interface DesignVersionInfo {
  id:                string;
  version_no:        number;
  label:             string | null;
  creation_method:   'INITIAL' | 'AUTO' | 'MANUAL' | 'IMPORTED' | 'RESTORED';
  created_at:        string;
  created_by:        string | null;
  is_current:        boolean;
  /** Frozen = its snapshot is kept; it never changes again */
  frozen:            boolean;
  frozen_at:         string | null;
  parent_version_id: string | null;
  counts:            (Record<string, number> & { assets?: number; cables?: number; inputs?: number; cable_m?: number }) | null;
  validation:        { errors?: number; warnings?: number; validated_at?: string } | null;
}

export interface DesignMove { kind: 'asset'; code: string; type: string; id: string; from: [number, number]; to: [number, number]; distance_m: number }

export interface DesignChange {
  kind: 'asset' | 'cable'; code: string; id: string; fields: string[];
  before: Record<string, unknown>; after: Record<string, unknown>;
  length_before_m?: number | null; length_after_m?: number | null; geometry_before?: GeoJSON.Geometry;
}

/** The four kinds of change a revision makes (chunk 1.5d). For a live asset: reuse it, change it (modify), retire it (remove). */
export type DesignChangeClass = 'add' | 'modify' | 'reuse' | 'remove';

export interface DesignClassifiedItem {
  class: DesignChangeClass;
  /** the design's own feature, or an existing live asset the design references */
  scope: 'design' | 'live';
  kind:  'asset' | 'cable'; code: string; type: string | null; id: string;
  detail: string | null;
}

/** GET /designs/{id}/compare?from=&to= */
export interface DesignCompare {
  from: number; to: number;
  /** the design's own features only */
  added: GeoJSON.Feature[]; removed: GeoJSON.Feature[]; moved: DesignMove[]; changed: DesignChange[];
  counts: { added: number; removed: number; moved: number; changed: number };
  /** every difference, design and live assets, as add / modify / reuse / remove; withdrawn live-asset proposals apart */
  classified: {
    items:     DesignClassifiedItem[];
    counts:    Record<DesignChangeClass, number>;
    withdrawn: { scope: 'live'; code: string; type: string | null; id: string; class: DesignChangeClass }[];
  };
}

/** POST /designs/{id}/versions/{no}/restore */
export interface DesignRestoreResult {
  version_no: number; restored_from: number; kept_as: number | null; inputs_restored: boolean;
  validation: { errors: number; warnings: number; info: number };
}

/** One entry of the network audit trail (network_audit_log + infrastructure_audit_log) */
export interface AuditEntry {
  id: string; entity_type: string; entity_id: string | null; entity_code: string | null; action: string;
  actor: string; occurred_at: string; changed_fields: string[];
  old: Record<string, unknown> | null; new: Record<string, unknown> | null; source: 'network' | 'infrastructure';
}

// ── Network GIS (Phase 9) — design and BOQ approval ──────────
// Mirrors app/modules/approval/service.py.

export type ApprovalSubject = 'DESIGN_VERSION' | 'BOQ' | 'VARIATION';
export type DesignApprovalStatus = 'PENDING' | 'APPROVED' | 'REJECTED' | 'WITHDRAWN';

export interface ApprovalStep {
  step_no: number; key: string; label: string; feature_key: string;
  status: 'WAITING' | 'PENDING' | 'APPROVED' | 'REJECTED' | 'CANCELLED';
  decided_by: string | null; decided_at: string | null; comment: string | null;
}

export interface ApprovalComment {
  id: string; asset_id: string | null; cable_id: string | null; target_code: string | null;
  lng: number | null; lat: number | null; body: string; author: string | null; created_at: string;
  resolved: boolean; resolved_by: string | null;
}

export interface ApprovalRequest {
  id: string; subject_type: ApprovalSubject; subject_id: string; revision: number; status: DesignApprovalStatus;
  note: string | null; submitted_by: string | null; submitted_at: string; decided_at: string | null;
  /** Design: the validation summary and counts at submission. BOQ: the frozen quantities and street rows */
  payload: Record<string, unknown> & { quantities?: DesignBoqQuantity[]; version_no?: number;
                                       validation?: { errors: number; warnings: number } };
  steps: ApprovalStep[]; comments: ApprovalComment[]; pending_step: string | null;
  can_decide?: boolean; can_withdraw?: boolean;
}

/** What deployment (Phase 10) needs, for the current version */
export interface ApprovalGate {
  design: DesignApprovalStatus | null; boq: DesignApprovalStatus | null;
  design_approved: boolean; boq_approved: boolean; can_deploy: boolean; reasons: string[];
  /** chunk 2.8: the approved BOQ baseline bound to the current version, i.e. what release hands to construction */
  baseline?: { id: string; boq_number: string; content_hash: string; version_no: number | null;
                amount?: string | null; currency?: string | null } | null;
}

/** GET /designs/{id}/approvals */
export interface ApprovalOverview {
  requests: ApprovalRequest[]; gate: ApprovalGate; can_submit_design: boolean; can_submit_boq: boolean;
}

/** GET /approvals/{id}/boq-diff */
export interface BoqDiff {
  revision: number; previous_revision: number | null; quantities: DesignBoqQuantity[]; changes: DesignBoqChange[];
}

// ── Deployment (Network GIS Phase 10) ────────────────────────

export type DeploymentAction = 'install' | 'test' | 'verify' | 'fail';
export interface DeploymentItem { kind: 'asset' | 'cable'; id: string }

export interface DeploymentRecord {
  handover?: HandoverRecord | null;
  status: 'IN_PROGRESS' | 'ACCEPTED' | 'PROMOTED'; started_at: string; note: string | null; promoted_at: string | null;
  accepted_at?: string | null; asbuilt_version_no?: number | null;
  asbuilt_boq?: { boq_number: string; status: string; request_id: string; amount: string | null; currency: string } | null;
  /** chunk 3.1: the construction package -- exactly what was released */
  package_number?: string; boq_number?: string | null; boq_content_hash?: string | null; version_no?: number | null;
  summary: { assets: number; cables: number; cable_m: number; version_no: number } | null;
  /** chunk 4.4: this package's id and name, and the packages it still waits for before it can be handed over */
  id?: string; label?: string | null; waiting_for?: string[];
}

/** Chunk 4.4 (DC-40..42): one of a design's construction packages */
export interface PackageSummary {
  id: string; package_number: string; label: string | null; status: 'IN_PROGRESS' | 'ACCEPTED' | 'PROMOTED'; items: number;
  depends_on: { package_id: string; package_number: string; label: string | null; status: string; in_service: boolean;
                origin: 'connectivity' | 'manual'; reason: string | null }[];
  waiting_for: string[];
}
/** What a release would be made against, and how much of the design is not released yet */
export interface ReleaseState {
  can_release: boolean; unreleased: number; unreleased_changes: number; reasons: string[]; version_id: string | null;
  baseline: { id: string; boq_number: string; content_hash: string; version_no: number | null; amount?: string | null;
              currency?: string | null } | null;
}
/** GET /designs/{id}/deployment/proposals: a suggested package (the feeder side, or an FDT area) */
export interface PackageProposal {
  label: string;
  items: { kind: 'asset' | 'cable' | 'change'; id: string; code: string; type: string }[];
  counts: { asset: number; cable: number; change: number };
}

export interface HandoverRecord {
  id: string; package_number: string; version_no: number; published_at: string;
  id_map: { kind: 'asset' | 'cable' | 'connection'; proposed_id: string; operational_id: string;
            change_kind: 'ADD' | 'REUSE' | 'MODIFY' | 'RETIRE' }[];
}

/** Design length vs as-built (cables), or how far a device moved from its designed spot */
export interface DeploymentVariance {
  kind: 'asset' | 'cable'; id: string; code: string;
  design_m: number | null; asbuilt_m: number | null; moved_m: number | null;
  difference_m?: number; difference_pct?: number;
}

/** GET /designs/{id}/deployment */
export interface DeploymentProgress {
  deployment: DeploymentRecord | null;
  gate: ApprovalGate;
  items: number; states: Partial<Record<NetLifecycleStatus, number>>;
  installed: number; verified: number; installed_pct: number; verified_pct: number;
  fats: { total: number; installed: number; verified: number };
  cable_m: { planned: number; installed: number };
  per_fdt: { fdt: string; state: NetLifecycleStatus; fats: number; installed: number; verified: number }[];
  variance: DeploymentVariance[];
  ready_to_accept?: boolean; ready_to_promote: boolean; not_verified: number;
  /** chunk 3.2: what the field submitted, pending review first */
  submissions?: FieldSubmission[];
  /** chunk 3.4: per item needing tests -- required kinds, tests recorded (with complete evidence count), what's missing */
  quality?: ItemQuality[];
  /** chunk 4.3: required inspections (DC-38) and defects (DC-39); null before a package is released */
  inspections?: InspectionOverview | null;
  /** U14: whether this person may download evidence files (the project's assigned department and people) */
  can_download_evidence?: boolean;
  /** chunk 4.4: all the design's packages (the one shown is `deployment`) and what can still be released */
  packages?: PackageSummary[];
  release?: ReleaseState;
}

/** chunk 3.4 */
/** A completely uploaded evidence file (U14): downloadable by the project's assigned department and people */
export interface EvidenceFile { id: string; filename: string; size_bytes: number }

export interface ItemQuality {
  kind: 'asset' | 'cable'; id: string; code: string; type: string; state: NetLifecycleStatus;
  required: string[];
  tests: { id: string; test_kind: string; result: 'PASS' | 'FAIL'; reading: Record<string, unknown>; tested_at: string; evidence: number;
           files?: EvidenceFile[] }[];
  missing: string[]; verify_override_reason: string | null;
}

/** chunk 3.2: a field submission -- recorded, then reviewed; nothing changes before acceptance */
export interface FieldSubmission {
  id: string;
  kind: 'ASSET_POSITION' | 'CABLE_ROUTE' | 'SUBSTITUTION' | 'CONNECTION' | 'DEVICE_ID';
  target_kind: 'asset' | 'cable' | null; target_id: string | null; target_code: string | null;
  payload: Record<string, unknown>;
  status: 'SUBMITTED' | 'ACCEPTED' | 'REJECTED';
  note: string | null; client_op_id: string | null; submitted_at: string; reviewed_at: string | null;
  review_note: string | null; stale: boolean;
  /** chunk 3.3: how it compares with the released design, and its variation */
  measure?: { measure: 'moved_m' | 'length_change_m' | 'scope' | 'device_id'; value?: number; limit?: number; designed_m?: number; captured_m?: number } | null;
  needs_variation?: boolean;
  variation?: { id: string; status: DesignApprovalStatus; revision: number; payload: Record<string, unknown> } | null;
}

/** POST /designs/{id}/deployment/progress */
export interface DeploymentAdvanceResult {
  changed: { code: string; from: NetLifecycleStatus; to: NetLifecycleStatus }[];
  refused: { code: string; state: NetLifecycleStatus; reason: string }[];
  progress: DeploymentProgress;
}

/** Chunk 4.3: inspections and defects of a construction package (DC-38, DC-39). */
export interface FieldInspection {
  id: string; kind: string; result: 'PASS' | 'FAIL'; note: string | null; inspected_at: string;
  inspected_by: string | null; inspected_by_id: string | null; evidence: number; files?: EvidenceFile[];
}
export interface FieldDefect {
  id: string; severity: 'BLOCKING' | 'MINOR'; status: 'OPEN' | 'FIXED' | 'VERIFIED' | 'WAIVED'; description: string;
  target_kind: 'package' | 'asset' | 'cable'; target_code: string | null; raised_at: string; raised_by: string | null;
  fix_note: string | null; fixed_at: string | null; fixed_by: string | null; fixed_by_id: string | null;
  verified_at: string | null; verified_by: string | null; waive_reason: string | null; waived_at: string | null;
  waived_by: string | null; evidence: number; files?: EvidenceFile[];
}
export interface InspectionOverview {
  required: string[]; inspections: FieldInspection[]; defects: FieldDefect[];
  /** what still stops acceptance on inspections (the acceptor's own inspection is refused at acceptance) */
  missing: string[];
  /** blocking defects open or fixed-but-unverified */
  open_blocking: number;
}

/** GET /designs/{id}/deployment/quantities (chunk 4.1). Quantities are exact decimals, sent as strings. */
export interface QuantityLine {
  line_key: string; kind: 'engineering' | 'priced'; item: string; code: string | null; group: string | null;
  unit: string; rule: string | null; origin: string;
  /** a reused live asset: existing plant, not construction progress */
  existing: boolean;
  sources: number; removed_sources: number;
  baseline: string;
  /** the part of the baseline no feature accounts for (manual lines): not measurable from the field */
  unattributed: string | null;
  reported: string | null; verified: string | null;
  /** null until the package is accepted as built */
  accepted: string | null; difference: string | null;
  /** a line that exists only as built (scope added by variation) */
  added?: boolean;
  /** the baseline line's id (null for a line that exists only as built) */
  id: string | null;
  purchase: boolean;
  /** chunk 4.2: material movements against a purchased line; unaccounted = issued − returned − installed */
  materials: { issued: string; returned: string; installed: string; unaccounted: string } | null;
}

/** POST /designs/{id}/deployment/materials (chunk 4.2, DC-36) */
export interface MaterialMovement {
  id: string; boq_item_id: string; kind: 'ISSUE' | 'RETURN'; quantity: string; unit: string; note: string | null;
  client_op_id: string | null; recorded_by: string | null; recorded_at: string;
}
export interface DeploymentQuantities {
  package_number: string | null; status?: string;
  baseline: { id: string; boq_number: string } | null;
  as_built: { id: string; boq_number: string; status: string } | null;
  lines: QuantityLine[];
  totals: { group: string; unit: string; baseline: string; reported: string; verified: string; accepted: string }[];
}

/** POST /designs/{id}/promote */
export interface PromoteResult {
  handover: HandoverRecord | null;
  promoted: { assets: number; cables: number; cable_m: number; version_no: number };
  design_status: DesignStatus;
}

// ── Product catalogue (chunk 2.3; backend app/modules/catalogue) ─────
// Rates and quantities are exact decimals, sent as strings.

export type ProductCategory = 'material' | 'labor' | 'consumable' | 'equipment_rental' | 'permit' | 'service';
export type FeatureKind = 'asset' | 'cable';

export interface CatalogueProduct {
  product_class?: string | null;
  id: string; product_code: string; product_name: string; category: ProductCategory; description: string | null;
  unit: string; standard_cost: string | null; rate_updated_at: string | null; supplier: string | null;
  lead_time_days: number | null; is_active: boolean; updated_at: string;
}

export interface CatalogueTemplateSummary {
  id: string; name: string; description: string | null; feature_kind: FeatureKind | null; feature_type: string | null;
  is_active: boolean; updated_at: string; items: number;
}

export interface CatalogueTemplateItem {
  id: string; product_id: string; product_code: string; product_name: string; unit: string; standard_cost: string | null;
  product_active: boolean; quantity: string; sort_order: number; note: string | null;
}

export interface CatalogueTemplate extends Omit<CatalogueTemplateSummary, 'items'> { items: CatalogueTemplateItem[] }

export interface CatalogueMapping {
  id: string; feature_kind: FeatureKind; feature_type: string; fiber_count: number | null;
  attribute_match: Record<string, string | number | boolean>; priority: number; note: string | null;
  product_id: string; product_code: string; product_name: string; product_active: boolean; created_at: string;
}

export interface CatalogueLengthClass {
  id: string; cable_category: string; fiber_count: number | null; max_length_m: string | null; min_spare_m: string;
  product_id: string; product_code: string; product_name: string; unit: string;
}

export interface CatalogueFeatureTypes {
  asset: { value: string; label: string }[]; cable: { value: string; label: string }[]; categories: ProductCategory[];
}

// ── Priced BOQ and the BOQ Manager (chunks 2.4, 2.5) ─────────
// Quantities, rates and amounts are exact decimals, sent as strings.

export type PricedOrigin = 'derived' | 'template' | 'manual';

export interface PricedLine {
  key: string; origin: PricedOrigin; group: string; rule: string; product_id: string; code: string; item: string;
  unit: string; quantity: string; rate: string | null; rate_date: string | null; total: string | null;
  template_id: string | null; template: string | null; note: string | null; sources: number; feature_ids: string[];
}

export interface BoqWarning { code: string; message: string; [k: string]: unknown }

export interface PricedBoq {
  lines: PricedLine[]; amount: string; currency: string | null; warnings: BoqWarning[]; unpriced_lines: number;
}

export interface BoqChoices {
  templates: { template_id: string; name: string; feature_kind: FeatureKind | null; feature_type: string | null;
               is_active: boolean; loaded_at: string }[];
  adjustments: { id: string; kind: 'add' | 'exclude'; product_id: string; product_code: string; product_name: string;
                 unit: string; template_id: string | null; quantity: string | null; reason: string; created_at: string }[];
}

export interface BoqListRow {
  request_id: string; id: string; boq_number: string; revision: number; status: string; amount: string | null;
  currency: string | null; warnings: number; origin: 'submitted' | 'backfill'; submitted_at: string | null;
  approved_at: string | null; design_id: string; design_name: string; project_id: string; project_name: string;
  version_no: number | null;
  /** chunk 2.6: the project's chain */
  role: BoqRole | null; sequence: number | null; parent_number: string | null; released_at: string | null;
}

export type BoqRole = 'master' | 'child';

export interface BoqChainMember {
  id: string; request_id: string; boq_number: string; role: BoqRole | null; sequence: number | null; status: string;
  parent_id: string | null; amount: string | null; currency: string | null; released_at: string | null;
}

export interface BoqParentChange {
  code: string | null; item: string; unit: string; kind: 'added' | 'removed' | 'changed';
  before: string; after: string; change: string;
  total_before?: string; total_after?: string; total_change?: string; rate_before?: string | null; rate_after?: string | null;
}

export interface BoqChain {
  role: BoqRole | null; sequence: number | null; members: BoqChainMember[]; parent: BoqChainMember | null;
  changes: { priced: BoqParentChange[]; engineering: BoqParentChange[]; amount_before: string | null;
             amount_after: string | null; amount_change: string | null } | null;
}

export interface BaselineSource { kind: string; feature_id: string; lineage_id: string | null; quantity: string }

export interface BaselineLine {
  id: string; key: string; group: string | null; item: string; code: string | null; quantity: string; unit: string;
  origin: string; rule: string | null; purchase: boolean; pieces: number | null; fiber_count: number | null;
  kind: 'priced' | 'engineering'; product_id: string | null; rate: string | null; total: string | null;
  rate_date: string | null; rate_source: string | null; template_id: string | null; note: string | null;
  sources: BaselineSource[];
}

export interface BoqBaseline {
  id: string; design_id: string; design_version_id: string; approval_request_id: string; revision: number;
  boq_number: string; status: string; rule_version: string | null; content_hash: string | null; origin: string;
  allowances: Record<string, unknown> | null; currency: string | null; amount: string | null; warnings: BoqWarning[];
  role: BoqRole | null; sequence: number | null; released_at: string | null;
  rules: Record<string, string>; lines: BaselineLine[];
}

export interface BoqDetail {
  baseline: BoqBaseline;
  request: ApprovalRequest;
  design: { id: string; name: string; status: string; project_id: string; project_name: string; version_no: number | null };
  diff: BoqDiff;
  chain: BoqChain;
}
