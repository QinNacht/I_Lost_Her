import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { Edit3, Search, ShieldCheck, Trash2, UserPlus, Users, X } from 'lucide-react';
import { ConfirmModal } from '../components/ConfirmModal';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import {
  createUserAccount,
  deleteUserAccount,
  extractApiError,
  fetchUsers,
  updateUserAccount,
} from '../services/api';
import type { FieldErrors, StudentVerificationStatus, User } from '../types';

export function UsersPage() {
  const { user: currentUser } = useAuth();
  const { showToast } = useToast();

  const [users, setUsers] = useState<User[]>([]);
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);

  const [modalOpen, setModalOpen] = useState(false);
  const [editingUser, setEditingUser] = useState<User | null>(null);
  const [form, setForm] = useState({
    username: '',
    email: '',
    first_name: '',
    last_name: '',
    password: '',
    is_staff: false,
    is_active: true,
    verification_status: 'pending' as StudentVerificationStatus,
  });
  const [saving, setSaving] = useState(false);
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});

  const [deleteTarget, setDeleteTarget] = useState<User | null>(null);
  const [deleting, setDeleting] = useState(false);

  const loadUsers = useCallback(async () => {
    setLoading(true);
    try {
      const list = await fetchUsers(search.trim());
      setUsers(list);
    } catch (err) {
      showToast(extractApiError(err).message, 'error');
    } finally {
      setLoading(false);
    }
  }, [search, showToast]);

  useEffect(() => {
    const timer = window.setTimeout(loadUsers, 200);
    return () => window.clearTimeout(timer);
  }, [loadUsers]);

  const openCreateModal = () => {
    setEditingUser(null);
    setForm({
      username: '',
      email: '',
      first_name: '',
      last_name: '',
      password: '',
      is_staff: false,
      is_active: true,
      verification_status: 'pending',
    });
    setFieldErrors({});
    setModalOpen(true);
  };

  const openEditModal = (target: User) => {
    setEditingUser(target);
    setForm({
      username: target.username,
      email: target.email,
      first_name: target.first_name,
      last_name: target.last_name,
      password: '',
      is_staff: target.is_staff,
      is_active: target.is_active,
      verification_status: target.verification_status || 'pending',
    });
    setFieldErrors({});
    setModalOpen(true);
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setFieldErrors({});
    setSaving(true);

    try {
      if (editingUser) {
        const res = await updateUserAccount(editingUser.id, {
          email: form.email.trim(),
          first_name: form.first_name.trim(),
          last_name: form.last_name.trim(),
          is_staff: form.is_staff,
          ...(editingUser.student_id
            ? { verification_status: form.verification_status }
            : { is_active: form.is_active }),
          ...(form.password ? { password: form.password } : {}),
        });
        showToast(res.message, 'success');
      } else {
        const res = await createUserAccount({
          username: form.username.trim(),
          email: form.email.trim(),
          first_name: form.first_name.trim(),
          last_name: form.last_name.trim(),
          password: form.password,
          is_staff: form.is_staff,
          is_active: form.is_active,
        });
        showToast(res.message, 'success');
      }
      setModalOpen(false);
      await loadUsers();
    } catch (err) {
      const parsed = extractApiError(err);
      setFieldErrors(parsed.errors);
      showToast(parsed.message, 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await deleteUserAccount(deleteTarget.id);
      showToast(`Deleted user ${deleteTarget.username}.`, 'info');
      setDeleteTarget(null);
      await loadUsers();
    } catch (err) {
      showToast(extractApiError(err).message, 'error');
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold text-[#0455e2]">
            <Users className="h-6 w-6" />
            User Management
          </h1>
          <p className="text-sm text-slate-600">
            Manage registered portal accounts, OSAS staff privileges, and active statuses.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="relative w-64">
            <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search users..."
              className="w-full rounded-xl border border-slate-300 bg-white py-2 pr-3 pl-9 text-sm focus:border-[#0455e2] focus:outline-none"
            />
          </div>

          <button
            type="button"
            onClick={openCreateModal}
            className="inline-flex items-center gap-2 rounded-xl bg-[#0455e2] px-4 py-2 text-sm font-semibold text-white hover:bg-[#033ea8]"
          >
            <UserPlus className="h-4 w-4" />
            Add User
          </button>
        </div>
      </div>

      {loading ? (
        <LoadingSpinner label="Loading user accounts..." />
      ) : (
        <div className="overflow-hidden rounded-2xl border border-blue-100 bg-white shadow-xs">
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-sm">
              <thead className="bg-blue-50/70 text-xs font-semibold text-slate-600 uppercase">
                <tr>
                  <th className="px-5 py-3">User</th>
                  <th className="px-5 py-3">Email</th>
                  <th className="px-5 py-3">Role</th>
                  <th className="px-5 py-3">Status</th>
                  <th className="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {users.map((u) => (
                  <tr key={u.id} className="hover:bg-slate-50/80">
                    <td className="px-5 py-3">
                      <p className="font-semibold text-slate-900">
                        {u.full_name}
                        {u.id === currentUser?.id && (
                          <span className="ml-2 rounded bg-blue-100 px-1.5 py-0.5 text-[10px] font-bold text-[#0455e2]">
                            YOU
                          </span>
                        )}
                      </p>
                      <p className="text-xs text-slate-500">@{u.username}</p>
                      {u.student_id && (
                        <p className="text-xs text-slate-500">
                          Student ID: {u.student_id} · {u.department} {u.year_section}
                        </p>
                      )}
                    </td>
                    <td className="px-5 py-3 text-slate-600">{u.email || '—'}</td>
                    <td className="px-5 py-3">
                      <span
                        className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                          u.is_superuser
                            ? 'bg-indigo-100 text-indigo-800'
                            : u.is_staff
                              ? 'bg-blue-100 text-[#0455e2]'
                              : 'bg-slate-100 text-slate-700'
                        }`}
                      >
                        {(u.is_staff || u.is_superuser) && <ShieldCheck className="h-3 w-3" />}
                        {u.role}
                      </span>
                    </td>
                    <td className="px-5 py-3">
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                          u.verification_status === 'active' || (!u.student_id && u.is_active)
                            ? 'bg-emerald-100 text-emerald-800'
                            : u.verification_status === 'pending'
                              ? 'bg-amber-100 text-amber-800'
                              : 'bg-red-100 text-red-700'
                        }`}
                      >
                        {u.student_id
                          ? u.verification_status
                            ? u.verification_status.charAt(0).toUpperCase() +
                              u.verification_status.slice(1)
                            : 'Pending'
                          : u.is_active
                            ? 'Active'
                            : 'Inactive'}
                      </span>
                    </td>
                    <td className="px-5 py-3 text-right">
                      <div className="inline-flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => openEditModal(u)}
                          className="rounded-lg border border-slate-200 p-1.5 text-slate-600 hover:bg-blue-50 hover:text-[#0455e2]"
                          aria-label={`Edit ${u.username}`}
                        >
                          <Edit3 className="h-4 w-4" />
                        </button>
                        {u.id !== currentUser?.id && (
                          <button
                            type="button"
                            onClick={() => setDeleteTarget(u)}
                            className="rounded-lg border border-slate-200 p-1.5 text-slate-600 hover:bg-red-50 hover:text-red-600"
                            aria-label={`Delete ${u.username}`}
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {modalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-xs"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-lg rounded-2xl bg-white p-6 shadow-2xl">
            <div className="mb-4 flex items-center justify-between border-b border-slate-100 pb-3">
              <h2 className="text-lg font-bold text-slate-900">
                {editingUser ? `Edit User (@${editingUser.username})` : 'Create New User'}
              </h2>
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-100"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <form onSubmit={handleSubmit} className="space-y-4">
              {!editingUser && (
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-600">
                    Username <span className="text-red-500">*</span>
                  </label>
                  <input
                    type="text"
                    required
                    value={form.username}
                    onChange={(e) => setForm((p) => ({ ...p, username: e.target.value }))}
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                  {fieldErrors.username?.map((err) => (
                    <p key={err} className="mt-1 text-xs text-red-600">{err}</p>
                  ))}
                </div>
              )}

              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-600">
                    First Name
                  </label>
                  <input
                    type="text"
                    value={form.first_name}
                    onChange={(e) => setForm((p) => ({ ...p, first_name: e.target.value }))}
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-600">
                    Last Name
                  </label>
                  <input
                    type="text"
                    value={form.last_name}
                    onChange={(e) => setForm((p) => ({ ...p, last_name: e.target.value }))}
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
              </div>

              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-600">Email</label>
                <input
                  type="email"
                  value={form.email}
                  onChange={(e) => setForm((p) => ({ ...p, email: e.target.value }))}
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
                {fieldErrors.email?.map((err) => (
                  <p key={err} className="mt-1 text-xs text-red-600">{err}</p>
                ))}
              </div>

              {editingUser?.student_id && (
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-600">
                    Student account status
                  </label>
                  <select
                    value={form.verification_status}
                    onChange={(e) =>
                      setForm((p) => ({
                        ...p,
                        verification_status: e.target.value as StudentVerificationStatus,
                      }))
                    }
                    disabled={editingUser.id === currentUser?.id}
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-100"
                  >
                    <option value="pending">Pending verification</option>
                    <option value="active">Active</option>
                    <option value="rejected">Rejected</option>
                    <option value="suspended">Suspended</option>
                  </select>
                </div>
              )}

              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-600">
                  {editingUser ? 'Reset Password (optional)' : 'Password *'}
                </label>
                <input
                  type="password"
                  required={!editingUser}
                  value={form.password}
                  onChange={(e) => setForm((p) => ({ ...p, password: e.target.value }))}
                  placeholder={editingUser ? 'Leave blank to keep current password' : 'Min. 8 chars'}
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
                {fieldErrors.password?.map((err) => (
                  <p key={err} className="mt-1 text-xs text-red-600">{err}</p>
                ))}
              </div>

              <div className="flex flex-wrap gap-6 pt-1">
                <label className="flex items-center gap-2 text-sm text-slate-700">
                  <input
                    type="checkbox"
                    checked={form.is_staff}
                    onChange={(e) => setForm((p) => ({ ...p, is_staff: e.target.checked }))}
                    className="h-4 w-4 rounded border-slate-300 text-[#0455e2]"
                  />
                  OSAS Staff privileges
                </label>

                {!editingUser?.student_id && (
                  <label className="flex items-center gap-2 text-sm text-slate-700">
                    <input
                      type="checkbox"
                      checked={form.is_active}
                      onChange={(e) => setForm((p) => ({ ...p, is_active: e.target.checked }))}
                      className="h-4 w-4 rounded border-slate-300 text-[#0455e2]"
                    />
                    Account active
                  </label>
                )}
              </div>

              <div className="flex justify-end gap-3 border-t border-slate-100 pt-4">
                <button
                  type="button"
                  onClick={() => setModalOpen(false)}
                  className="rounded-xl border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  className="rounded-xl bg-[#0455e2] px-5 py-2 text-sm font-semibold text-white hover:bg-[#033ea8] disabled:opacity-60"
                >
                  {saving ? 'Saving...' : editingUser ? 'Save User' : 'Create User'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      <ConfirmModal
        open={Boolean(deleteTarget)}
        title="Delete User Account"
        description={`Are you sure you want to delete user "@${deleteTarget?.username}"?`}
        confirmLabel="Delete User"
        loading={deleting}
        onConfirm={handleDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
