import { beforeEach, describe, expect, it } from 'vitest';
import { useAuthStore } from '../store/auth.store';
import { tokenStore } from '../api/client';
import { sameOriginReturnPath } from '../utils/auth';

const user = {
  id: 'user-1', username: 'operator', email: 'operator@example.test',
  role: { id: 'role-1', name: 'Staff', level: 1, is_system_role: false },
  role_level: 1, is_active: true,
};

describe('session state', () => {
  beforeEach(() => {
    // Back to the store's real initial state. clearAuth() would leave it
    // 'unauthenticated', so the bootstrap assertion below could never hold.
    useAuthStore.setState(useAuthStore.getInitialState(), true);
    tokenStore.clear();
    localStorage.clear();
  });

  it('keeps the bearer token in memory and marks bootstrap complete after server authentication', () => {
    expect(useAuthStore.getState().authStatus).toBe('initializing');
    useAuthStore.getState().setUser(user, 'access.jwt.value', 'tenant-1');
    expect(useAuthStore.getState().authStatus).toBe('authenticated');
    expect(tokenStore.get()).toBe('access.jwt.value');
    expect(localStorage.getItem('opsyn_access_token')).toBeNull();
    expect(localStorage.getItem('opsyn-auth')).toBeNull();
  });

  it('clears memory and persisted legacy bearer material on logout', () => {
    localStorage.setItem('opsyn_access_token', 'legacy-token');
    localStorage.setItem('opsyn-auth', '{"isAuth":true}');
    useAuthStore.getState().setUser(user, 'access.jwt.value');
    useAuthStore.getState().clearAuth();
    expect(tokenStore.get()).toBeNull();
    expect(useAuthStore.getState().authStatus).toBe('unauthenticated');
    expect(localStorage.getItem('opsyn_access_token')).toBeNull();
    expect(localStorage.getItem('opsyn-auth')).toBeNull();
  });

  it('accepts only same-origin login return paths', () => {
    expect(sameOriginReturnPath('/reports?range=30d')).toBe('/reports?range=30d');
    expect(sameOriginReturnPath('https://attacker.example')).toBe('/dashboard');
    expect(sameOriginReturnPath('//attacker.example')).toBe('/dashboard');
    expect(sameOriginReturnPath('/\\attacker.example')).toBe('/dashboard');
  });
});
