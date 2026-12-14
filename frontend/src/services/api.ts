import axios, { AxiosError } from 'axios';
import type {
  AnalyticsResponse,
  ApiErrorPayload,
  FieldErrors,
  Item,
  ItemsResponse,
  NotificationsResponse,
  StudentVerificationStatus,
  User,
} from '../types';

export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');

const api = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true,
  headers: {
    Accept: 'application/json',
  },
});

let csrfTokenCache: string | null = null;

export function setCsrfToken(token: string | null) {
  csrfTokenCache = token;
}

export async function ensureCsrfToken(): Promise<string> {
  if (csrfTokenCache) {
    return csrfTokenCache;
  }
  const response = await api.get<{ csrfToken: string }>('/api/auth/csrf/');
  csrfTokenCache = response.data.csrfToken;
  return csrfTokenCache;
}

api.interceptors.request.use(async (config) => {
  const method = (config.method || 'get').toUpperCase();
  if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
    const token = await ensureCsrfToken();
    config.headers.set('X-CSRFToken', token);
  }
  return config;
});

export function extractApiError(error: unknown): { message: string; errors: FieldErrors } {
  if (axios.isAxiosError(error)) {
    const axiosErr = error as AxiosError<ApiErrorPayload>;
    const data = axiosErr.response?.data;
    if (data) {
      return {
        message: data.detail || 'Request failed. Please check your input.',
        errors: data.errors || {},
      };
    }
    if (axiosErr.code === 'ERR_NETWORK') {
      return {
        message: 'Cannot reach the backend server. Ensure Django is running.',
        errors: {},
      };
    }
    return {
      message: axiosErr.message || 'An unexpected error occurred.',
      errors: {},
    };
  }
  return {
    message: error instanceof Error ? error.message : 'An unexpected error occurred.',
    errors: {},
  };
}

// Auth & Profile
export async function fetchCurrentUser(): Promise<User> {
  const res = await api.get<{ user: User }>('/api/auth/me/');
  return res.data.user;
}

export async function loginUser(payload: { username: string; password: string }): Promise<User> {
  const res = await api.post<{ user: User; csrfToken: string }>('/api/auth/login/', payload);
  if (res.data.csrfToken) {
    setCsrfToken(res.data.csrfToken);
  }
  return res.data.user;
}

export async function registerUser(payload: {
  username: string;
  email: string;
  first_name: string;
  last_name: string;
  student_id: string;
  department: string;
  year_section: string;
  password: string;
  confirm_password: string;
}): Promise<{ verification_status: StudentVerificationStatus; message: string }> {
  const res = await api.post<{ verification_status: StudentVerificationStatus; message: string }>(
    '/api/auth/register/',
    payload,
  );
  return res.data;
}

export async function logoutUser(): Promise<void> {
  const res = await api.post<{ csrfToken?: string }>('/api/auth/logout/');
  setCsrfToken(res.data.csrfToken || null);
}

export async function updateProfile(payload: {
  first_name?: string;
  last_name?: string;
  email?: string;
  current_password?: string;
  new_password?: string;
}): Promise<{ user: User; message: string }> {
  const res = await api.patch<{ user: User; message: string }>('/api/auth/me/', payload);
  return res.data;
}

// User Management (Staff)
export async function fetchUsers(search?: string): Promise<User[]> {
  const res = await api.get<{ users: User[] }>('/api/users/', {
    params: search ? { q: search } : undefined,
  });
  return res.data.users;
}

export async function createUserAccount(payload: {
  username: string;
  email: string;
  first_name: string;
  last_name: string;
  password: string;
  is_staff: boolean;
  is_active: boolean;
}): Promise<{ user: User; message: string }> {
  const res = await api.post<{ user: User; message: string }>('/api/users/', payload);
  return res.data;
}

export async function updateUserAccount(
  userId: number,
  payload: {
    email?: string;
    first_name?: string;
    last_name?: string;
    is_staff?: boolean;
    is_active?: boolean;
    password?: string;
    verification_status?: StudentVerificationStatus;
  },
): Promise<{ user: User; message: string }> {
  const res = await api.patch<{ user: User; message: string }>(`/api/users/${userId}/`, payload);
  return res.data;
}

export async function deleteUserAccount(userId: number): Promise<void> {
  await api.delete(`/api/users/${userId}/`);
}

// Items CRUD & Claim Processing
export interface ItemFilters {
  status?: string;
  department?: string;
  location?: string;
  sort?: string;
  q?: string;
}

export async function fetchItems(filters: ItemFilters = {}): Promise<ItemsResponse> {
  const params: Record<string, string> = {};
  if (filters.status) params.status = filters.status;
  if (filters.department) params.department = filters.department;
  if (filters.location) params.location = filters.location;
  if (filters.sort) params.sort = filters.sort;
  if (filters.q) params.q = filters.q;

  const res = await api.get<ItemsResponse>('/api/items/', { params });
  return res.data;
}

export async function fetchItemById(itemId: number | string): Promise<Item> {
  const res = await api.get<{ item: Item }>(`/api/items/${itemId}/`);
  return res.data.item;
}

export async function createItem(formData: FormData): Promise<{ item: Item; message: string }> {
  const res = await api.post<{ item: Item; message: string }>('/api/items/', formData);
  return res.data;
}

export async function updateItem(
  itemId: number | string,
  payload: FormData | Record<string, unknown>,
): Promise<{ item: Item; message: string }> {
  const res = await api.patch<{ item: Item; message: string }>(`/api/items/${itemId}/`, payload);
  return res.data;
}

export async function deleteItem(itemId: number | string): Promise<void> {
  await api.delete(`/api/items/${itemId}/`);
}

export async function processClaim(
  itemId: number | string,
  formData: FormData,
): Promise<{ item: Item; message: string }> {
  const res = await api.post<{ item: Item; message: string }>(
    `/api/items/${itemId}/process-claim/`,
    formData,
  );
  return res.data;
}

// Analytics & Notifications
export async function fetchAnalytics(): Promise<AnalyticsResponse> {
  const res = await api.get<AnalyticsResponse>('/api/analytics/');
  return res.data;
}

export async function fetchNotifications(): Promise<NotificationsResponse> {
  const res = await api.get<NotificationsResponse>('/api/notifications/');
  return res.data;
}

export default api;
