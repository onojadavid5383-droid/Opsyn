// ============================================================
// OPSYN — notification category map (NotificationsPage sidebar)
//
// Each notification's `type` string is chosen by the backend. A type
// missing from every list lands in the "System" catch-all, which is how
// mentions, push-backs and escalations went missing from their tabs.
// When the backend starts emitting a new type, add it here; the test in
// src/__tests__/notification-categories.test.ts lists the known ones.
// ============================================================

export interface NotificationCategory {
  key:   string;
  label: string;
  color: string;
  types: string[];
}

export const CATEGORIES: NotificationCategory[] = [
  {
    key:   'task',
    label: 'Task Activity',
    color: 'var(--color-teal)',
    types: ['task_assigned', 'task_overdue', 'deadline_reminder', 'task_created', 'task_done',
            'task_started', 'task_blocked', 'task_unblocked', 'state_change', 'task_restored',
            'task_deleted', 'task_archived', 'task_reopened'],
  },
  {
    key:   'mention',
    label: 'Mentions',
    color: 'var(--color-indigo)',
    types: ['mention', 'task_mentioned', 'archive_ref'],
  },
  {
    key:   'approval',
    label: 'Approvals',
    color: 'var(--color-green)',
    types: ['approval_needed', 'done_approved', 'done_rejected', 'task_completed',
            'completion_approved', 'design_approval',
            'onboarding_pending', 'onboarding_approved', 'onboarding_rejected',
            'shift_reassignment_requested', 'shift_reassignment_approved', 'shift_reassignment_rejected', 'shift_reassigned'],
  },
  {
    key:   'transfer',
    label: 'Dept Transfers',
    color: 'var(--color-amber)',
    types: ['dept_transfer', 'task_forwarded', 'task_pushed_back', 'push_back',
            'task_escalated', 'escalation', 'task_returned', 'forward_dept', 'return_dept',
            'pipeline_stage_advanced', 'pipeline_pushed_back'],
  },
  {
    key:   'system',
    label: 'System',
    color: 'var(--color-text-muted)',
    types: [],   // catch-all: outages, security alerts, exports, digests
  },
];

export function getCategoryForType(type: string): NotificationCategory {
  for (const cat of CATEGORIES.slice(0, -1)) {
    if (cat.types.includes(type)) return cat;
  }
  return CATEGORIES[CATEGORIES.length - 1]; // system
}

export const TYPE_ICONS: Record<string, string> = {
  task_assigned:       '✅',
  task_overdue:        '⏰',
  deadline_reminder:   '⏳',
  task_created:        '📝',
  task_done:           '✔️',
  task_started:        '▶️',
  task_blocked:        '🚫',
  task_unblocked:      '🔓',
  task_reopened:       '🔄',
  task_deleted:        '🗑️',
  mention:             '💬',
  task_mentioned:      '💬',
  archive_ref:         '📎',
  approval_needed:     '⏳',
  done_approved:       '✅',
  done_rejected:       '❌',
  completion_approved: '✅',
  task_completed:      '🎉',
  design_approval:     '📐',
  onboarding_pending:  '📋',
  onboarding_approved: '✅',
  onboarding_rejected: '❌',
  shift_reassignment_requested: '🕒',
  shift_reassignment_approved:  '✅',
  shift_reassignment_rejected:  '❌',
  shift_reassigned:             '🔁',
  dept_transfer:       '🔀',
  task_forwarded:      '➡️',
  task_pushed_back:    '⬅️',
  push_back:           '⬅️',
  task_escalated:      '🔺',
  escalation:          '🔺',
  task_returned:       '↩️',
  pipeline_stage_advanced: '⏩',
  pipeline_pushed_back:    '⏪',
  outage_critical:     '🔴',
  outage_warning:      '⚠️',
  outage_resolved:     '✅',
  outage_sla_breach:   '🚨',
  security_alert:      '🛡️',
  role_changed:        '⭐',
  staff_created:       '👤',
};
