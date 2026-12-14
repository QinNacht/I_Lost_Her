import { useState, type FormEvent } from 'react';
import { Link, Navigate, useNavigate } from 'react-router-dom';
import { UserPlus } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { extractApiError } from '../services/api';
import type { FieldErrors } from '../types';

export function RegisterPage() {
  const { user, register } = useAuth();
  const { showToast } = useToast();
  const navigate = useNavigate();

  const [form, setForm] = useState({
    username: '',
    email: '',
    first_name: '',
    last_name: '',
    student_id: '',
    department: '',
    year_section: '',
    password: '',
    confirm_password: '',
  });
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});

  if (user) {
    return <Navigate to="/" replace />;
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setErrorMsg('');
    setFieldErrors({});

    if (form.password !== form.confirm_password) {
      setFieldErrors({ confirm_password: ['Passwords do not match.'] });
      return;
    }

    setSubmitting(true);
    try {
      const result = await register(form);
      showToast(result.message, 'success');
      navigate('/login', { replace: true });
    } catch (err) {
      const parsed = extractApiError(err);
      setErrorMsg(parsed.message);
      setFieldErrors(parsed.errors);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-[#0455e2] via-[#0746b8] to-[#022a75] p-4">
      <div className="w-full max-w-lg rounded-3xl bg-white p-8 shadow-2xl sm:p-10">
        <div className="mb-6 flex items-center gap-3">
          <img
            src="/osas-logo.jpg"
            alt="OSAS Logo"
            className="h-12 w-12 rounded-full border border-blue-100 object-cover"
          />
          <div>
            <h1 className="text-2xl font-bold text-slate-900">Student Registration</h1>
            <p className="text-sm text-slate-500">Register for the OSAS Lost &amp; Found Portal</p>
          </div>
        </div>
        <p className="mb-5 rounded-xl bg-blue-50 px-4 py-3 text-sm text-blue-900">
          OSAS must verify your student details before you can sign in. Your student ID is private
          and is only used for verification.
        </p>

        {errorMsg && (
          <div className="mb-5 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {errorMsg}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-sm font-medium text-slate-700">
                First Name <span className="text-red-500">*</span>
              </label>
              <input
                type="text"
                required
                value={form.first_name}
                onChange={(e) => setForm((p) => ({ ...p, first_name: e.target.value }))}
                placeholder="Juan"
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-[#0455e2] focus:ring-2 focus:ring-[#0455e2]/20 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-sm font-medium text-slate-700">
                Last Name <span className="text-red-500">*</span>
              </label>
              <input
                type="text"
                required
                value={form.last_name}
                onChange={(e) => setForm((p) => ({ ...p, last_name: e.target.value }))}
                placeholder="Dela Cruz"
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-[#0455e2] focus:ring-2 focus:ring-[#0455e2]/20 focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label className="mb-1 block text-sm font-medium text-slate-700">
              Student ID <span className="text-red-500">*</span>
            </label>
            <input
              type="text"
              required
              value={form.student_id}
              onChange={(e) => setForm((p) => ({ ...p, student_id: e.target.value }))}
              autoComplete="off"
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-[#0455e2] focus:ring-2 focus:ring-[#0455e2]/20 focus:outline-none"
            />
            {fieldErrors.student_id?.map((err) => (
              <p key={err} className="mt-1 text-xs text-red-600">{err}</p>
            ))}
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-sm font-medium text-slate-700">
                Department or Program <span className="text-red-500">*</span>
              </label>
              <input
                type="text"
                required
                value={form.department}
                onChange={(e) => setForm((p) => ({ ...p, department: e.target.value }))}
                placeholder="e.g., BSIT"
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-[#0455e2] focus:ring-2 focus:ring-[#0455e2]/20 focus:outline-none"
              />
              {fieldErrors.department?.map((err) => (
                <p key={err} className="mt-1 text-xs text-red-600">{err}</p>
              ))}
            </div>
            <div>
              <label className="mb-1 block text-sm font-medium text-slate-700">
                Year and Section <span className="text-red-500">*</span>
              </label>
              <input
                type="text"
                required
                value={form.year_section}
                onChange={(e) => setForm((p) => ({ ...p, year_section: e.target.value }))}
                placeholder="e.g., 2-A"
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-[#0455e2] focus:ring-2 focus:ring-[#0455e2]/20 focus:outline-none"
              />
              {fieldErrors.year_section?.map((err) => (
                <p key={err} className="mt-1 text-xs text-red-600">{err}</p>
              ))}
            </div>
          </div>

          <div>
            <label className="mb-1 block text-sm font-medium text-slate-700">
              Username <span className="text-red-500">*</span>
            </label>
            <input
              type="text"
              required
              value={form.username}
              onChange={(e) => setForm((p) => ({ ...p, username: e.target.value }))}
              placeholder="jdelacruz"
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-[#0455e2] focus:ring-2 focus:ring-[#0455e2]/20 focus:outline-none"
            />
            {fieldErrors.username?.map((err) => (
              <p key={err} className="mt-1 text-xs text-red-600">{err}</p>
            ))}
          </div>

          <div>
            <label className="mb-1 block text-sm font-medium text-slate-700">
              Personal Email <span className="text-slate-400">(optional, private)</span>
            </label>
            <input
              type="email"
              value={form.email}
              onChange={(e) => setForm((p) => ({ ...p, email: e.target.value }))}
              placeholder="name@example.com"
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-[#0455e2] focus:ring-2 focus:ring-[#0455e2]/20 focus:outline-none"
            />
            {fieldErrors.email?.map((err) => (
              <p key={err} className="mt-1 text-xs text-red-600">{err}</p>
            ))}
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-sm font-medium text-slate-700">
                Password <span className="text-red-500">*</span>
              </label>
              <input
                type="password"
                required
                value={form.password}
                onChange={(e) => setForm((p) => ({ ...p, password: e.target.value }))}
                placeholder="Min. 8 characters"
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-[#0455e2] focus:ring-2 focus:ring-[#0455e2]/20 focus:outline-none"
              />
              {fieldErrors.password?.map((err) => (
                <p key={err} className="mt-1 text-xs text-red-600">{err}</p>
              ))}
            </div>

            <div>
              <label className="mb-1 block text-sm font-medium text-slate-700">
                Confirm Password <span className="text-red-500">*</span>
              </label>
              <input
                type="password"
                required
                value={form.confirm_password}
                onChange={(e) => setForm((p) => ({ ...p, confirm_password: e.target.value }))}
                placeholder="Repeat password"
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-[#0455e2] focus:ring-2 focus:ring-[#0455e2]/20 focus:outline-none"
              />
              {fieldErrors.confirm_password?.map((err) => (
                <p key={err} className="mt-1 text-xs text-red-600">{err}</p>
              ))}
            </div>
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#0455e2] px-4 py-2.5 text-sm font-semibold text-white shadow-md transition hover:bg-[#033ea8] disabled:opacity-60"
          >
            <UserPlus className="h-4 w-4" />
            {submitting ? 'Submitting registration...' : 'Submit for OSAS Verification'}
          </button>
        </form>

        <p className="mt-6 text-center text-sm text-slate-600">
          Already registered?{' '}
          <Link to="/login" className="font-semibold text-[#0455e2] hover:underline">
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}
