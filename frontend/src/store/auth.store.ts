// ============================================================
// OPSYN AUTH STORE — Zustand
// Single source of truth for auth session
// ============================================================

import { create } from 'zustand';
import type { AuthUser } from '@shared';
import { tokenStore } from '../api/client';

export interface AuthState {
  user:          AuthUser | null;
  isAuth:        boolean;
  roleLevel:     number;
  tenantId:      string | null;
  idleTimeoutMinutes: number;
  authStatus: 'initializing' | 'authenticated' | 'unauthenticated';

  setUser:        (user: AuthUser, token: string, tenantId?: string | null) => void;
  clearAuth:      () => void;
  updateUser:     (partial: Partial<AuthUser>) => void;
  setAuthStatus: (status: AuthState['authStatus']) => void;
  setIdleTimeoutMinutes: (minutes: number) => void;
}

export const useAuthStore = create<AuthState>()((set, get) => ({
      user:         null,
      isAuth:       false,
      roleLevel:    0,
      tenantId:     null,
      idleTimeoutMinutes: 30,
      authStatus: 'initializing',

      setUser: (user, token, tenantId = null) => {
        tokenStore.set(token);
        set({ user, isAuth: true, roleLevel: user.role.level, tenantId, authStatus: 'authenticated' });
      },

      clearAuth: () => {
        tokenStore.clear();
        localStorage.removeItem('opsyn_access_token');
        localStorage.removeItem('opsyn-auth');
        set({ user: null, isAuth: false, roleLevel: 0, tenantId: null, authStatus: 'unauthenticated' });
      },

      updateUser: (partial) => {
        const user = get().user;
        if (user) set({ user: { ...user, ...partial } });
      },

      setAuthStatus: (status) => set({ authStatus: status, isAuth: status === 'authenticated' }),
      setIdleTimeoutMinutes: (minutes) => set({ idleTimeoutMinutes: minutes }),
    }));

// ── Selectors ─────────────────────────────────────────────────
export const selectUser      = (s: AuthState) => s.user;
export const selectIsAuth    = (s: AuthState) => s.isAuth;
export const selectRoleLevel = (s: AuthState) => s.roleLevel;
export const selectTenantId  = (s: AuthState) => s.tenantId;
