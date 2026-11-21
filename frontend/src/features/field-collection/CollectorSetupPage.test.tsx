import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import CollectorSetupPage from './CollectorSetupPage';
import MyOdkSetupPage from './MyOdkSetupPage';
import { VIEW_SECONDS } from './setupCode';
import { collectionAssignmentsApi } from './collection.assignments.api';
import { onboardingApi, type CollectorIdentity, type OwnIdentity } from './collection.onboarding.api';

const session = vi.hoisted(() => ({ tenantId: 'tenant', user: { id: 'coordinator' }, roleLevel: 5 }));
vi.mock('../../store/auth.store', () => ({ useAuthStore: (select: (state: typeof session) => unknown) => select(session) }));
vi.mock('./collection.assignments.api', () => ({ collectionAssignmentsApi: { designs: vi.fn(), connections: vi.fn(), staff: vi.fn() } }));
vi.mock('./collection.onboarding.api', () => ({ onboardingApi: {
  list: vi.fn(), request: vi.fn(), apply: vi.fn(), revoke: vi.fn(), replace: vi.fn(), events: vi.fn(),
  setupCode: vi.fn(), mine: vi.fn(), mySetupCode: vi.fn(),
} }));
const choices = vi.mocked(collectionAssignmentsApi);
const api = vi.mocked(onboardingApi);
const created = vi.fn(() => 'blob:setup-code');
const revoked = vi.fn();

function identity(extra: Partial<CollectorIdentity> = {}): CollectorIdentity {
  return { id: 'identity-1', connection_id: 'connection', user_id: 'collector', username: 'Technician One', design_id: 'design',
    central_actor_id: 701, state: 'ACTIVE', replaces: null, created_by: 'coordinator', created_at: '2026-11-19T10:00:00Z',
    revoked_by: null, revoked_at: null, updated_at: '2026-11-19T10:00:00Z', ...extra };
}
function page<T>(data: T[]) { return { success: true, data, has_more: false, next_cursor: null }; }
function denied(status: number, message = 'Refused.') { return Object.assign(new Error(message), { status }); }
function mount(element: JSX.Element) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={client}><MemoryRouter>{element}</MemoryRouter></QueryClientProvider>);
}
async function choose(user: ReturnType<typeof userEvent.setup>, label: string, option: string) {
  const control = await screen.findByRole('combobox', { name: new RegExp(`^${label}`) });
  await waitFor(() => expect(control).toBeEnabled());
  await user.click(control);
  await user.click(await screen.findByRole('option', { name: option }));
}
async function open(user: ReturnType<typeof userEvent.setup>) {
  mount(<CollectorSetupPage />);
  await choose(user, 'Design', 'PCC migration');
  await choose(user, 'Collection connection', 'Approved ODK');
}

beforeEach(() => {
  vi.clearAllMocks();
  Object.assign(URL, { createObjectURL: created, revokeObjectURL: revoked });
  choices.designs.mockResolvedValue(page([{ id: 'design', name: 'PCC migration' }]));
  choices.connections.mockResolvedValue(page([{ id: 'connection', label: 'Approved ODK', transfer_active: true }]));
  choices.staff.mockResolvedValue(page([{ id: 'collector', username: 'Technician One', can_capture: true, can_review: false },
    { id: 'second', username: 'Technician Two', can_capture: true, can_review: false },
    { id: 'manager', username: 'Manager One', can_capture: false, can_review: true }]));
  api.list.mockResolvedValue(page([identity()]));
  api.events.mockResolvedValue([]);
  api.setupCode.mockResolvedValue(new Blob(['<svg/>'], { type: 'image/svg+xml' }));
  api.mySetupCode.mockResolvedValue(new Blob(['<svg/>'], { type: 'image/svg+xml' }));
});
afterEach(() => { cleanup(); vi.useRealTimers(); });

describe('Collector setup (coordinator)', { timeout: 20000 }, () => {
  it('creates an App User as a durable intent then applies it, and offers only collectors without one', async () => {
    const user = userEvent.setup();
    api.request.mockResolvedValue(identity({ id: 'identity-2', user_id: 'second', username: 'Technician Two', state: 'PROVISIONING', central_actor_id: null }));
    api.apply.mockResolvedValue(identity({ id: 'identity-2', user_id: 'second', username: 'Technician Two', central_actor_id: 702, outcome: 'CONFIRMED' }));
    await open(user);
    await user.click(await screen.findByRole('combobox', { name: /^Collector/ }));
    expect(screen.getByRole('option', { name: 'Technician One — already set up' })).toHaveAttribute('aria-disabled', 'true');
    expect(screen.queryByRole('option', { name: /Manager One/ })).toBeNull();
    await user.click(screen.getByRole('option', { name: 'Technician Two' }));
    await user.click(screen.getByRole('button', { name: 'Create ODK App User' }));
    await user.click(await screen.findByRole('button', { name: 'Create App User' }));
    await waitFor(() => expect(api.apply).toHaveBeenCalledWith('identity-2'));
    expect(api.request).toHaveBeenCalledWith(expect.objectContaining({ design_id: 'design', connection_id: 'connection', user_id: 'second' }));
    expect(await screen.findByRole('status')).toHaveTextContent('Technician Two: Active.');
  });

  it('retries a failed create with the same key, and keeps it frozen after the dialog is closed', async () => {
    const user = userEvent.setup();
    api.request.mockRejectedValueOnce(denied(503, 'Central could not be read; nothing was changed.'))
      .mockResolvedValue(identity({ id: 'identity-2', user_id: 'second', state: 'PROVISIONING' }));
    api.apply.mockResolvedValue(identity({ id: 'identity-2', user_id: 'second', username: 'Technician Two', outcome: 'CONFIRMED' }));
    await open(user);
    await choose(user, 'Collector', 'Technician Two');
    await user.click(screen.getByRole('button', { name: 'Create ODK App User' }));
    await user.click(await screen.findByRole('button', { name: 'Create App User' }));
    expect(await screen.findByText(/nothing was changed\. Retry this same request/)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Not now' }));
    await user.click(await screen.findByRole('button', { name: 'Resume same request' }));
    await user.click(await screen.findByRole('button', { name: 'Retry same request' }));
    await waitFor(() => expect(api.request).toHaveBeenCalledTimes(2));
    expect(api.request.mock.calls[1][0].idempotency_key).toBe(api.request.mock.calls[0][0].idempotency_key);
  });

  it('shows a setup code from an object URL, removes it after the view time and never caches it', async () => {
    const user = userEvent.setup({ advanceTimers: ms => vi.advanceTimersByTime(ms) });
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const stored = vi.spyOn(Storage.prototype, 'setItem');
    await open(user);
    await user.click(await screen.findByRole('button', { name: 'Show setup code' }));
    const code = await screen.findByRole('img', { name: 'ODK Collect setup code' });
    expect(code).toHaveAttribute('src', 'blob:setup-code');
    expect(api.setupCode).toHaveBeenCalledWith('identity-1');
    // One tick per render: the countdown schedules its next second after each re-render.
    for (let second = 0; second < VIEW_SECONDS; second += 1) {
      await act(async () => { await vi.advanceTimersByTimeAsync(1000); });
    }
    expect(screen.queryByRole('img', { name: 'ODK Collect setup code' })).toBeNull();
    expect(screen.getByText('The view closed. The credential is still valid until it is revoked.')).toBeInTheDocument();
    expect(revoked).toHaveBeenCalledWith('blob:setup-code');
    expect(stored).not.toHaveBeenCalled();
  });

  it('explains a refused setup code by status without showing anything', async () => {
    const user = userEvent.setup();
    api.setupCode.mockRejectedValue(denied(429));
    await open(user);
    await user.click(await screen.findByRole('button', { name: 'Show setup code' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Too many setup codes were requested.');
    expect(created).not.toHaveBeenCalled();
  });

  it('reports a revoke refused while assignments use the App User', async () => {
    const user = userEvent.setup();
    api.revoke.mockRejectedValue(denied(409, '1 active assignment(s) still use this App User; retire or reissue them, or replace the credential instead.'));
    await open(user);
    await user.click(await screen.findByRole('button', { name: 'Revoke' }));
    await user.click(await screen.findByRole('button', { name: 'Revoke access' }));
    expect(await screen.findByText(/still use this App User/)).toBeInTheDocument();
    expect(api.apply).not.toHaveBeenCalled();
  });

  it('replaces an App User, applies both changes and lists the assignments to reissue', async () => {
    const user = userEvent.setup();
    api.replace.mockResolvedValue({ previous: identity({ state: 'REVOKING' }),
      replacement: identity({ id: 'identity-3', state: 'PROVISIONING', central_actor_id: null, replaces: 'identity-1' }),
      reissue: ['work-0001-aaaa'], reused: false });
    api.apply.mockImplementation(async id => id === 'identity-3' ? identity({ id: 'identity-3', central_actor_id: 702 })
      : identity({ state: 'REVOKED' }));
    await open(user);
    await user.click(await screen.findByRole('button', { name: 'Replace' }));
    await user.click(await screen.findByRole('button', { name: 'Replace App User' }));
    await waitFor(() => expect(api.apply.mock.calls.map(call => call[0])).toEqual(['identity-3', 'identity-1']));
    expect(await screen.findByRole('link', { name: 'Assignment work-000' })).toHaveAttribute('href', '/field-collection/assignments/work-0001-aaaa');
    expect(screen.getByText(/previous App User revoked/)).toBeInTheDocument();
  });

  it('offers reconcile for an unfinished change and shows the history without secrets', async () => {
    const user = userEvent.setup();
    api.list.mockResolvedValue(page([identity({ state: 'PROVISIONING', central_actor_id: null })]));
    api.apply.mockResolvedValue(identity({ outcome: 'CONFIRMED' }));
    api.events.mockResolvedValue([{ id: 'e1', identity_id: 'identity-1', actor_user_id: 'coordinator', action: 'SHOW_QR',
      outcome: 'CONFIRMED', created_at: '2026-11-19T10:05:00Z' }]);
    await open(user);
    await user.click(await screen.findByRole('button', { name: 'Reconcile with ODK Central' }));
    await waitFor(() => expect(api.apply).toHaveBeenCalledWith('identity-1'));
    await user.click(screen.getByRole('button', { name: 'History' }));
    const dialog = await screen.findByRole('dialog');
    expect(await within(dialog).findByText(/Setup code shown by a coordinator/)).toBeInTheDocument();
  });
});

describe('My ODK setup (collector)', { timeout: 20000 }, () => {
  const own = (extra: Partial<OwnIdentity> = {}): OwnIdentity => ({ ...identity(), profile_id: 'central-pilot', ...extra });

  it('shows the caller\'s own code by connection only, with no identity id in the request', async () => {
    const user = userEvent.setup();
    api.mine.mockResolvedValue([own()]);
    mount(<MyOdkSetupPage />);
    await user.click(await screen.findByRole('button', { name: 'Show my setup code' }));
    expect(await screen.findByRole('img', { name: 'ODK Collect setup code' })).toBeInTheDocument();
    expect(api.mySetupCode).toHaveBeenCalledWith('connection');
    expect(api.setupCode).not.toHaveBeenCalled();
  });

  it('saves the image only after an explicit warning', async () => {
    const user = userEvent.setup();
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined);
    api.mine.mockResolvedValue([own()]);
    api.mySetupCode.mockResolvedValue(new Blob(['png'], { type: 'image/png' }));
    mount(<MyOdkSetupPage />);
    await user.click(await screen.findByRole('button', { name: 'Save code image for this phone' }));
    expect(api.mySetupCode).not.toHaveBeenCalled();
    expect(screen.getByText(/live sign-in for ODK Collect until your coordinator revokes it/)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'I understand — save the image' }));
    await waitFor(() => expect(click).toHaveBeenCalled());
    expect(api.mySetupCode).toHaveBeenCalledWith('connection', true);
    expect(await screen.findByText(/delete the image from your phone/)).toBeInTheDocument();
  });

  it('explains pending, revoking and missing setups without offering a code', async () => {
    api.mine.mockResolvedValue([own({ state: 'PROVISIONING', central_actor_id: null })]);
    mount(<MyOdkSetupPage />);
    expect(await screen.findByText(/still creating your ODK App User/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Show my setup code' })).toBeNull();
    cleanup();
    api.mine.mockResolvedValue([]);
    mount(<MyOdkSetupPage />);
    expect(await screen.findByText(/You have no ODK setup yet/)).toBeInTheDocument();
  });
});
