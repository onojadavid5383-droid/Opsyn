import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowLeftRight, CalendarDays, ChevronLeft, ChevronRight, Clock3, Layers3, Plus, Users } from 'lucide-react';
import { shiftsApi } from '../../api/index';
import { staffApi } from '../../api/staff.api';
import type { ApiError } from '../../api/client';
import { GlassModal, GlassSelect } from '../../components/glass';
import { useToast } from '../../components/ui/Toast';
import { useAuthStore } from '../../store/auth.store';
import type { Shift, ShiftAssignment, ShiftReassignmentRequest } from '@shared';
import styles from './ShiftSchedulerPage.module.css';

function getMondayOf(date: Date): Date {
  const monday = new Date(date);
  monday.setDate(date.getDate() + (date.getDay() === 0 ? -6 : 1 - date.getDay()));
  monday.setHours(0, 0, 0, 0);
  return monday;
}

function addDays(date: Date, count: number): Date {
  const result = new Date(date);
  result.setDate(result.getDate() + count);
  return result;
}

function dateKey(date: Date): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}

function initials(name: string): string {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map(part => part[0]).join('').toUpperCase();
}

function dayLabel(date: Date): string {
  return date.toLocaleDateString('en-GB', { weekday: 'short', day: '2-digit', month: 'short' });
}

function formatWeek(date: Date): string {
  return date.toLocaleDateString('en-GB', { day: '2-digit', month: 'long', year: 'numeric' });
}

function formatCommentTime(value: string | null): string {
  if (!value) return '';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? '' : date.toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'short' });
}

function ShiftSelect({ value, onChange, shifts }: { value: string; onChange: (value: string) => void; shifts: Shift[] }) {
  return (
    <div className={styles.field}>
      <label htmlFor="shift-template">Shift template</label>
      <GlassSelect
        id="shift-template"
        value={value}
        onChange={onChange}
        options={shifts.map(shift => ({ value: shift.id, label: `${shift.name} (${shift.start_time}–${shift.end_time})` }))}
        placeholder="Choose a shift"
      />
    </div>
  );
}

export default function ShiftSchedulerPage() {
  const queryClient = useQueryClient();
  const toast = useToast();
  const canManageShifts = useAuthStore(state => state.roleLevel >= 3);
  const currentUserId = useAuthStore(state => state.user?.id);
  const [weekStart, setWeekStart] = useState(() => getMondayOf(new Date()));
  const [modal, setModal] = useState<{ type: 'assign' | 'detail'; userId?: string; date?: string; assignment?: ShiftAssignment } | null>(null);
  const [decisionModal, setDecisionModal] = useState<{ request: ShiftReassignmentRequest; status: 'approved' | 'rejected' } | null>(null);
  const [assignShiftId, setAssignShiftId] = useState('');
  const [assignNotes, setAssignNotes] = useState('');
  const [commentDraft, setCommentDraft] = useState('');
  const [reassignmentReason, setReassignmentReason] = useState('');
  const [replacementUserId, setReplacementUserId] = useState('');
  const [reviewReason, setReviewReason] = useState('');

  const weekKey = dateKey(weekStart);
  const { data: weekData, isLoading } = useQuery({
    queryKey: ['shifts', 'weekly', weekKey],
    queryFn: () => shiftsApi.getWeekly(weekKey),
    refetchInterval: 60000,
  });
  const { data: shiftsData } = useQuery({ queryKey: ['shifts', 'list'], queryFn: () => shiftsApi.list() });
  const { data: staffData } = useQuery({ queryKey: ['staff', 'active'], queryFn: () => staffApi.list({ status: 'active', size: 200 }) });
  const detailAssignmentId = modal?.type === 'detail' ? modal.assignment?.id : undefined;
  const { data: myReassignmentRequests = [], isLoading: requestsLoading } = useQuery({
    queryKey: ['shifts', 'reassignment-requests', detailAssignmentId],
    queryFn: () => shiftsApi.listReassignmentRequests(detailAssignmentId!),
    enabled: !!detailAssignmentId && (!!canManageShifts || modal?.type === 'detail' && modal.assignment?.user_id === currentUserId),
  });
  const { data: pendingReassignmentRequests = [], isLoading: pendingRequestsLoading } = useQuery({
    queryKey: ['shifts', 'reassignment-requests', 'pending'],
    queryFn: shiftsApi.listPendingReassignmentRequests,
    enabled: canManageShifts,
    refetchInterval: 30000,
  });
  const { data: handoverComments = [], isLoading: commentsLoading } = useQuery({
    queryKey: ['shifts', 'handover-comments', detailAssignmentId],
    queryFn: () => shiftsApi.listHandoverComments(detailAssignmentId!),
    enabled: !!detailAssignmentId,
  });

  const createAssignment = useMutation({
    mutationFn: (payload: { shift_id: string; user_id: string; date: string; notes?: string }) => shiftsApi.createAssignment(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['shifts', 'weekly', weekKey] });
      setModal(null);
      setAssignShiftId('');
      setAssignNotes('');
      toast.success('Shift assigned');
    },
    onError: (error: ApiError) => toast.error('Could not assign shift', error?.response?.data?.detail || 'Check the selected staff member and date.'),
  });
  const cancelAssignment = useMutation({
    mutationFn: (id: string) => shiftsApi.updateAssignmentStatus(id, 'cancelled'),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['shifts', 'weekly', weekKey] });
      setModal(null);
      toast.info('Shift assignment cancelled');
    },
    onError: (error: ApiError) => toast.error('Could not cancel shift', error?.response?.data?.detail || 'Please try again.'),
  });
  const postHandoverComment = useMutation({
    mutationFn: (payload: { assignmentId: string; body: string }) => shiftsApi.postHandoverComment(payload.assignmentId, payload.body),
    onSuccess: (_comment, payload) => {
      queryClient.invalidateQueries({ queryKey: ['shifts', 'handover-comments', payload.assignmentId] });
      setCommentDraft('');
      toast.success('Handover comment posted');
    },
    onError: (error: ApiError) => toast.error('Could not post handover comment', error?.detail ?? error?.message ?? 'Please try again.'),
  });
  const requestReassignment = useMutation({
    mutationFn: (payload: { assignmentId: string; reason: string }) => shiftsApi.requestReassignment(payload.assignmentId, payload.reason),
    onSuccess: (_request, payload) => {
      queryClient.invalidateQueries({ queryKey: ['shifts', 'reassignment-requests', payload.assignmentId] });
      queryClient.invalidateQueries({ queryKey: ['shifts', 'reassignment-requests', 'pending'] });
      queryClient.invalidateQueries({ queryKey: ['notifications'] });
      setReassignmentReason('');
      toast.success('Reassignment request sent to team leads, managers, and superadmins');
    },
    onError: (error: ApiError) => toast.error('Could not request reassignment', error?.detail ?? error?.message ?? 'Please try again.'),
  });
  const decideReassignment = useMutation({
    mutationFn: (payload: { requestId: string; assignmentId: string; status: 'approved' | 'rejected'; review_reason: string; new_assignee_id?: string }) =>
      shiftsApi.decideReassignmentRequest(payload.requestId, {
        status: payload.status,
        review_reason: payload.review_reason,
        new_assignee_id: payload.new_assignee_id,
      }),
    onSuccess: (request, payload) => {
      queryClient.invalidateQueries({ queryKey: ['shifts', 'reassignment-requests', 'pending'] });
      queryClient.invalidateQueries({ queryKey: ['shifts', 'reassignment-requests', payload.assignmentId] });
      queryClient.invalidateQueries({ queryKey: ['shifts', 'weekly'] });
      queryClient.invalidateQueries({ queryKey: ['notifications'] });
      setDecisionModal(null);
      setReplacementUserId('');
      setReviewReason('');
      toast.success(payload.status === 'approved' ? 'Shift reassigned' : 'Reassignment request rejected');
      void request;
    },
    onError: (error: ApiError) => toast.error('Could not review request', error?.detail ?? error?.message ?? 'Please try again.'),
  });

  const assignments: ShiftAssignment[] = useMemo(() => (weekData as any)?.assignments ?? [], [weekData]);
  const shifts: Shift[] = Array.isArray(shiftsData) ? shiftsData : [];
  const staff: any[] = (staffData as any)?.items ?? (Array.isArray(staffData) ? staffData : []);
  const activeAssignments = assignments.filter(assignment => assignment.status !== 'cancelled');
  const coveredStaff = new Set(activeAssignments.map(assignment => assignment.user_id)).size;
  const assignmentLookup = useMemo(() => {
    const lookup: Record<string, ShiftAssignment> = {};
    assignments.forEach(assignment => {
      if (assignment.status !== 'cancelled') lookup[`${assignment.user_id}__${assignment.date}`] = assignment;
    });
    return lookup;
  }, [assignments]);
  const weekDays = Array.from({ length: 7 }, (_, index) => addDays(weekStart, index));
  const todayKey = dateKey(new Date());

  const openAssign = (userId: string, date: string) => {
    if (!canManageShifts) return;
    setAssignShiftId('');
    setAssignNotes('');
    setModal({ type: 'assign', userId, date });
  };
  const openDetails = (assignment: ShiftAssignment) => {
    setCommentDraft('');
    setReassignmentReason('');
    setModal({ type: 'detail', assignment });
  };
  const openReassignmentDecision = (request: ShiftReassignmentRequest, status: 'approved' | 'rejected') => {
    setReplacementUserId('');
    setReviewReason('');
    setDecisionModal({ request, status });
  };

  return (
    <main className={styles.page}>
      <header className={styles.hero}>
        <div className={styles.heroCopy}>
          <span className={styles.eyebrow}><CalendarDays size={14} /> OPERATIONS ROTA</span>
          <h1>NOC shift scheduler</h1>
          <p>Plan coverage and keep the team in sync across the week.</p>
        </div>
        <div className={styles.weekControls} aria-label="Schedule week controls">
          <button className={styles.iconButton} onClick={() => setWeekStart(current => addDays(current, -7))} aria-label="Previous week" title="Previous week"><ChevronLeft size={18} /></button>
          <button className={styles.todayButton} onClick={() => setWeekStart(getMondayOf(new Date()))}>This week</button>
          <button className={styles.iconButton} onClick={() => setWeekStart(current => addDays(current, 7))} aria-label="Next week" title="Next week"><ChevronRight size={18} /></button>
        </div>
        <div className={styles.weekStamp}>
          <span>WEEK STARTING</span>
          <strong>{formatWeek(weekStart)}</strong>
        </div>
      </header>

      <section className={styles.content}>
        <div className={styles.metrics} aria-label="Weekly shift summary">
          <article className={styles.metricCard}>
            <span className={`${styles.metricIcon} ${styles.teal}`}><Clock3 size={17} /></span>
            <div><strong>{activeAssignments.length}</strong><span>Shifts scheduled</span></div>
          </article>
          <article className={styles.metricCard}>
            <span className={`${styles.metricIcon} ${styles.green}`}><Users size={17} /></span>
            <div><strong>{coveredStaff}<small> / {staff.length}</small></strong><span>Staff covered</span></div>
          </article>
          <article className={styles.metricCard}>
            <span className={`${styles.metricIcon} ${styles.purple}`}><Layers3 size={17} /></span>
            <div><strong>{shifts.length}</strong><span>Shift templates</span></div>
          </article>
        </div>

        {canManageShifts && <section className={styles.reassignmentQueue} aria-label="Shift reassignment requests">
          <div className={styles.reassignmentQueueHeader}>
            <div className={styles.reassignmentQueueTitle}>
              <span><ArrowLeftRight size={15} /></span>
              <div><h2>Reassignment requests</h2><p>Review duty change requests from the team</p></div>
            </div>
            <span className={styles.requestCount}>{pendingReassignmentRequests.length} pending</span>
          </div>
          {pendingRequestsLoading ? <div className={styles.queueEmpty}>Loading requests…</div>
            : pendingReassignmentRequests.length === 0 ? <div className={styles.queueEmpty}>No reassignment requests need review.</div>
            : <div className={styles.reassignmentList}>
              {pendingReassignmentRequests.map(request => <article className={styles.reassignmentCard} key={request.id}>
                <div className={styles.reassignmentCardTop}>
                  <div><strong>{request.shift_name}</strong><span>{request.date} · {request.start_time}–{request.end_time}</span></div>
                  <span className={styles.pendingPill}>Needs review</span>
                </div>
                <div className={styles.requesterLine}>Requested by <strong>{request.requester_name}</strong></div>
                <p className={styles.requestReason}>{request.reason}</p>
                <div className={styles.requestActions}>
                  <button className={styles.rejectRequestButton} onClick={() => openReassignmentDecision(request, 'rejected')}>Reject</button>
                  <button className={styles.approveRequestButton} onClick={() => openReassignmentDecision(request, 'approved')}>Approve & reassign</button>
                </div>
              </article>)}
            </div>}
        </section>}

        <section className={styles.rotaCard} aria-label="Weekly staff rota">
          <div className={styles.rotaHeader}>
            <div>
              <h2>Weekly rota</h2>
              <p>{staff.length} active staff · {weekDays[0].toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })} – {weekDays[6].toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })}</p>
            </div>
            <span className={styles.permissionNote}>{canManageShifts ? 'Select an empty day to assign a shift' : 'Read only · shift changes require a team lead, manager, or superadmin'}</span>
          </div>

          <div className={styles.tableScroll} tabIndex={0} role="region" aria-label="Weekly rota, scroll horizontally to see all days">
            {isLoading ? (
              <div className={styles.emptyState}>Loading this week’s rota…</div>
            ) : staff.length === 0 ? (
              <div className={styles.emptyState}>No active staff found for this schedule.</div>
            ) : (
              <table className={styles.rotaTable}>
                <thead>
                  <tr>
                    <th className={styles.staffHeading}>Staff member</th>
                    {weekDays.map(date => {
                      const key = dateKey(date);
                      return <th key={key} className={key === todayKey ? styles.todayHeading : undefined}>
                        <span>{date.toLocaleDateString('en-GB', { weekday: 'short' })}</span>
                        <strong>{date.toLocaleDateString('en-GB', { day: '2-digit', month: 'short' })}</strong>
                        {key === todayKey && <em>Today</em>}
                      </th>;
                    })}
                  </tr>
                </thead>
                <tbody>
                  {staff.map((person: any) => {
                    const profile = person.profile || person;
                    const name = profile.first_name ? `${profile.first_name} ${profile.last_name ?? ''}`.trim() : (person.email ?? 'Staff member');
                    const subtitle = profile.job_title ?? profile.role_name ?? person.email ?? 'Active staff';
                    return <tr key={person.id}>
                      <th scope="row" className={styles.staffCell}>
                        <span className={styles.avatar}>{initials(name) || 'S'}</span>
                        <span className={styles.staffIdentity}><strong title={name}>{name}</strong><small title={subtitle}>{subtitle}</small></span>
                      </th>
                      {weekDays.map(date => {
                        const key = dateKey(date);
                        const assignment = assignmentLookup[`${person.id}__${key}`];
                        return <td key={key} className={key === todayKey ? styles.todayCell : undefined}>
                          {assignment ? <button
                            type="button"
                            className={styles.shiftBlock}
                            style={{ '--shift-color': (assignment.shift as any)?.color ?? '#06b6d4' } as React.CSSProperties}
                            onClick={() => openDetails(assignment)}
                            aria-label={`${(assignment.shift as any)?.name ?? 'Shift'} for ${name} on ${dayLabel(date)}`}
                          >
                            <strong>{(assignment.shift as any)?.name ?? 'Shift'}</strong>
                            <span>{(assignment.shift as any)?.start_time ?? '—'}–{(assignment.shift as any)?.end_time ?? '—'}</span>
                          </button> : <button
                            type="button"
                            className={styles.emptySlot}
                            disabled={!canManageShifts}
                            onClick={() => openAssign(person.id, key)}
                            aria-label={canManageShifts ? `Assign shift to ${name} on ${dayLabel(date)}` : `No shift assigned for ${name} on ${dayLabel(date)}`}
                            title={canManageShifts ? 'Assign shift' : 'Only team leads and managers can modify shifts'}
                          >
                            {canManageShifts ? <><Plus size={15} /><span>Assign</span></> : <span className={styles.emptyDash}>—</span>}
                          </button>}
                        </td>;
                      })}
                    </tr>;
                  })}
                </tbody>
              </table>
            )}
          </div>
        </section>

        {shifts.length > 0 && <section className={styles.templates} aria-label="Shift template legend">
          <div className={styles.templatesTitle}>Shift types</div>
          {shifts.map(shift => <div className={styles.templateChip} key={shift.id}>
            <span style={{ background: shift.color }} />
            <strong>{shift.name}</strong>
            <small>{shift.start_time}–{shift.end_time}</small>
          </div>)}
        </section>}
      </section>

      {modal?.type === 'assign' && <GlassModal open onClose={() => setModal(null)} ariaLabel="Assign shift" size="sm">
        <div className={styles.modalTitle}>Assign shift</div>
        <p className={styles.modalDate}>Select a template for <strong>{modal.date}</strong></p>
        <ShiftSelect value={assignShiftId} onChange={setAssignShiftId} shifts={shifts} />
        <div className={styles.field}>
          <label htmlFor="shift-notes">Notes <span>Optional</span></label>
          <input id="shift-notes" value={assignNotes} onChange={event => setAssignNotes(event.target.value)} placeholder="Add handover notes" />
        </div>
        {shifts.length === 0 && <div className={styles.noTemplates}>No shift templates are available. Create one in Settings → Shift templates.</div>}
        <div className={styles.modalActions}>
          <button className={styles.secondaryButton} onClick={() => setModal(null)}>Cancel</button>
          <button className={styles.primaryButton} disabled={!assignShiftId || createAssignment.isPending} onClick={() => createAssignment.mutate({
            shift_id: assignShiftId,
            user_id: modal.userId!,
            date: modal.date!,
            notes: assignNotes || undefined,
          })}>{createAssignment.isPending ? 'Assigning…' : 'Assign shift'}</button>
        </div>
      </GlassModal>}

      {modal?.type === 'detail' && modal.assignment && <GlassModal open onClose={() => setModal(null)} ariaLabel="Shift assignment details" size="sm">
        <div className={styles.modalTitle}>Shift details</div>
        <p className={styles.modalDate}>Shift information and handover.</p>
        <dl className={styles.detailList}>
          <div><dt>Shift</dt><dd>{(modal.assignment.shift as any)?.name ?? '—'}</dd></div>
          <div><dt>Date</dt><dd>{modal.assignment.date}</dd></div>
          <div><dt>Hours</dt><dd>{(modal.assignment.shift as any)?.start_time ?? '—'}–{(modal.assignment.shift as any)?.end_time ?? '—'}</dd></div>
          <div><dt>Status</dt><dd><span className={styles.statusPill}>{modal.assignment.status}</span></dd></div>
        </dl>
        {modal.assignment.user_id === currentUserId && modal.assignment.status !== 'cancelled' && modal.assignment.status !== 'swapped' && <section className={styles.reassignmentRequestSection}>
          <div className={styles.handoverHeading}>
            <strong>Request reassignment</strong>
            <span>A team lead, manager, or superadmin must review it</span>
          </div>
          {requestsLoading ? <div className={styles.commentEmpty}>Loading request status…</div> : <>
            {myReassignmentRequests.map(request => <article className={styles.requestStatusCard} key={request.id}>
              <div className={styles.commentMeta}>
                <strong>Request {request.status}</strong>
                <time dateTime={request.created_at ?? undefined}>{formatCommentTime(request.reviewed_at ?? request.created_at ?? null)}</time>
              </div>
              <p><b>Reason:</b> {request.reason}</p>
              {request.review_reason && <p><b>Manager response:</b> {request.review_reason}</p>}
            </article>)}
            {!myReassignmentRequests.some(request => request.status === 'pending') && <>
              <textarea
                className={styles.commentInput}
                value={reassignmentReason}
                maxLength={3000}
                onChange={event => setReassignmentReason(event.target.value)}
                placeholder="Explain why you need this duty reassigned…"
                aria-label="Reason for requesting shift reassignment"
              />
              <div className={styles.handoverFooter}>
                <span>{reassignmentReason.length}/3000</span>
                <button
                  className={styles.primaryButton}
                  disabled={!reassignmentReason.trim() || requestReassignment.isPending}
                  onClick={() => requestReassignment.mutate({ assignmentId: modal.assignment!.id, reason: reassignmentReason.trim() })}
                >{requestReassignment.isPending ? 'Sending…' : 'Send request'}</button>
              </div>
            </>}
          </>}
        </section>}
        <section className={styles.handoverSection}>
          <div className={styles.handoverHeading}>
            <strong>Handover comments</strong>
            <span>Posts cannot be edited or removed</span>
          </div>
          <div className={styles.commentThread} aria-live="polite">
            {modal.assignment.notes && <article className={styles.comment}>
              <div className={styles.commentMeta}><strong>Assignment note</strong><span>Added when shift was scheduled</span></div>
              <p>{modal.assignment.notes}</p>
            </article>}
            {commentsLoading ? <div className={styles.commentEmpty}>Loading handover comments…</div>
              : handoverComments.length === 0 && !modal.assignment.notes ? <div className={styles.commentEmpty}>No handover comments yet.</div>
              : handoverComments.map(comment => <article className={styles.comment} key={comment.id}>
                <div className={styles.commentMeta}><strong>{comment.author_name}</strong><time dateTime={comment.created_at ?? undefined}>{formatCommentTime(comment.created_at)}</time></div>
                <p>{comment.body}</p>
              </article>)}
          </div>
          {(canManageShifts || modal.assignment.user_id === currentUserId) && <div className={styles.commentComposer}>
            <textarea
              className={styles.commentInput}
              value={commentDraft}
              maxLength={5000}
              onChange={event => setCommentDraft(event.target.value)}
              placeholder={'Share what was completed and what the next shift should follow up on…'}
              aria-label="Write a handover comment"
            />
            <div className={styles.handoverFooter}>
              <span>{commentDraft.length}/5000</span>
              <button
                className={styles.primaryButton}
                disabled={!commentDraft.trim() || postHandoverComment.isPending}
                onClick={() => postHandoverComment.mutate({ assignmentId: modal.assignment!.id, body: commentDraft.trim() })}
              >{postHandoverComment.isPending ? 'Posting…' : 'Post comment'}</button>
            </div>
          </div>}
        </section>
        <div className={styles.modalActions}>
          <button className={styles.secondaryButton} onClick={() => setModal(null)}>Close</button>
          {canManageShifts && modal.assignment.status !== 'cancelled' && <button
            className={styles.dangerButton}
            disabled={cancelAssignment.isPending}
            onClick={() => cancelAssignment.mutate(modal.assignment!.id)}
          >{cancelAssignment.isPending ? 'Cancelling…' : 'Cancel shift'}</button>}
        </div>
      </GlassModal>}

      {decisionModal && <GlassModal open onClose={() => setDecisionModal(null)} ariaLabel={`${decisionModal.status} shift reassignment`} size="sm">
        <div className={styles.modalTitle}>{decisionModal.status === 'approved' ? 'Approve and reassign duty' : 'Reject reassignment request'}</div>
        <p className={styles.modalDate}>
          {decisionModal.request.requester_name} · {decisionModal.request.shift_name} · {decisionModal.request.date}
        </p>
        <div className={styles.decisionRequestReason}><strong>Request reason</strong><p>{decisionModal.request.reason}</p></div>
        {decisionModal.status === 'approved' && <div className={styles.field}>
          <label htmlFor="replacement-staff">Reassign duty to</label>
          <GlassSelect
            id="replacement-staff"
            value={replacementUserId}
            onChange={setReplacementUserId}
            options={staff
              .filter((person: any) => person.id !== decisionModal.request.current_assignee_id)
              .map((person: any) => {
                const profile = person.profile || person;
                const name = profile.first_name ? `${profile.first_name} ${profile.last_name ?? ''}`.trim() : (person.email ?? 'Staff member');
                return { value: person.id, label: `${name}${person.email && profile.first_name ? ` · ${person.email}` : ''}` };
              })}
            placeholder="Choose the new assignee"
          />
        </div>}
        <div className={styles.field}>
          <label htmlFor="reassignment-review-reason">Decision reason <span>Sent to the requester{decisionModal.status === 'approved' ? ' and new assignee' : ''}</span></label>
          <textarea
            id="reassignment-review-reason"
            className={styles.commentInput}
            value={reviewReason}
            maxLength={3000}
            onChange={event => setReviewReason(event.target.value)}
            placeholder={decisionModal.status === 'approved' ? 'Explain the approval and handover…' : 'Explain why this request was rejected…'}
          />
        </div>
        <div className={styles.modalActions}>
          <button className={styles.secondaryButton} onClick={() => setDecisionModal(null)}>Cancel</button>
          <button
            className={decisionModal.status === 'approved' ? styles.approveRequestButton : styles.rejectRequestButton}
            disabled={!reviewReason.trim() || (decisionModal.status === 'approved' && !replacementUserId) || decideReassignment.isPending}
            onClick={() => decideReassignment.mutate({
              requestId: decisionModal.request.id,
              assignmentId: decisionModal.request.assignment_id,
              status: decisionModal.status,
              review_reason: reviewReason.trim(),
              ...(decisionModal.status === 'approved' ? { new_assignee_id: replacementUserId } : {}),
            })}
          >{decideReassignment.isPending ? 'Saving…' : decisionModal.status === 'approved' ? 'Approve & reassign' : 'Reject request'}</button>
        </div>
      </GlassModal>}
    </main>
  );
}
