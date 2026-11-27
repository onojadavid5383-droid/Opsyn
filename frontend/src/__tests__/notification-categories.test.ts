// Gap remediation, Phase 5.1 — every notification type the backend emits
// must land in its intended sidebar tab, not the "System" catch-all.
// The lists below mirror the backend's emitted `type` strings; update them
// together with notificationCategories.ts when the backend adds a type.
import { describe, expect, it } from 'vitest';
import { CATEGORIES, TYPE_ICONS, getCategoryForType } from '../pages/notifications/notificationCategories';

const EXPECTED: Record<string, string[]> = {
  // backend/app/modules/tasks/service.py + router.py (_notify / _notify_department)
  task:     ['task_assigned', 'task_deleted', 'task_reopened', 'deadline_reminder'],
  mention:  ['task_mentioned'],
  approval: ['approval_needed', 'completion_approved',
             // approval/service.py, shifts/router.py
             'design_approval', 'shift_reassignment_requested', 'shift_reassignment_approved',
             'shift_reassigned'],
  transfer: ['push_back', 'escalation', 'dept_transfer',
             // events/handlers/project_stage_*.py
             'pipeline_stage_advanced', 'pipeline_pushed_back'],
  // tasks/sla_checker.py, smartolt/handler.py, tasks/export_monitor.py
  system:   ['outage_warning', 'outage_sla_breach', 'outage_critical', 'security_alert',
             'export_report', 'weekly_digest'],
};

describe('notification categories', () => {
  for (const [key, types] of Object.entries(EXPECTED)) {
    for (const t of types) {
      it(`${t} → ${key}`, () => {
        expect(getCategoryForType(t).key).toBe(key);
      });
    }
  }

  it('unknown types fall back to System', () => {
    expect(getCategoryForType('something_new').key).toBe('system');
  });

  it('no type is listed in two categories', () => {
    const seen = new Map<string, string>();
    for (const cat of CATEGORIES) {
      for (const t of cat.types) {
        expect(seen.get(t), `${t} in ${seen.get(t)} and ${cat.key}`).toBeUndefined();
        seen.set(t, cat.key);
      }
    }
  });

  it('every non-system backend type has an icon', () => {
    for (const [key, types] of Object.entries(EXPECTED)) {
      if (key === 'system') continue;
      for (const t of types) expect(TYPE_ICONS[t], t).toBeDefined();
    }
  });
});
