import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import {
  ensureCsrfToken,
  fetchCurrentUser,
  loginUser,
  logoutUser,
  registerUser,
} from '../services/api';
import type { StudentVerificationStatus, User } from '../types';

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  login: (username: string, password: string) => Promise<User>;
  register: (payload: {
    username: string;
    email: string;
    first_name: string;
    last_name: string;
    student_id: string;
    department: string;
    year_section: string;
    password: string;
    confirm_password: string;
  }) => Promise<{ verification_status: StudentVerificationStatus; message: string }>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
  setUser: React.Dispatch<React.SetStateAction<User | null>>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshUser = useCallback(async () => {
    try {
      await ensureCsrfToken();
      const current = await fetchCurrentUser();
      setUser(current);
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshUser();
  }, [refreshUser]);

  const login = useCallback(async (username: string, password: string) => {
    const loggedIn = await loginUser({ username, password });
    setUser(loggedIn);
    return loggedIn;
  }, []);

  const register = useCallback(
    async (payload: {
      username: string;
      email: string;
      first_name: string;
      last_name: string;
      student_id: string;
      department: string;
      year_section: string;
      password: string;
      confirm_password: string;
    }) => {
      return registerUser(payload);
    },
    [],
  );

  const logout = useCallback(async () => {
    await logoutUser();
    setUser(null);
  }, []);

  return (
    <AuthContext.Provider value={{ user, loading, login, register, logout, refreshUser, setUser }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return ctx;
}
