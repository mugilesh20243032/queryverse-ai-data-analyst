import { useState, type FormEvent } from "react";
import { motion } from "framer-motion";
import { LockKeyhole, User } from "lucide-react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { ApiError } from "../shared";
import { useAuth } from "../app/auth";
import { Btn, Logo } from "../ui/kit";

export default function Login() {
  const { me, signIn } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from ?? "/app";
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const dest = from === "/login" || from === "/" ? "/app" : from;

  if (me) return <Navigate to={dest} replace />;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await signIn(username.trim(), password);
      navigate(dest, { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't sign in. Is the backend running?");
      setPassword("");
    } finally {
      setBusy(false);
    }
  }

  const field = "ring-focus h-11 w-full rounded-lg border hairline bg-bg/70 pl-10 pr-3 text-sm text-ink placeholder:text-faint transition-colors focus:border-accent/60";
  return (
    <main className="ambient relative grid min-h-dvh place-items-center bg-bg px-4">
      <div aria-hidden className="grid-bg pointer-events-none absolute inset-0" />
      <motion.div initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.45, ease: [0.22, 1, 0.36, 1] }} className="relative z-10 w-full max-w-sm">
        <Link to="/" className="ring-focus mb-8 inline-flex rounded-lg"><Logo size={34} /></Link>
        <h1 className="font-display text-2xl font-semibold tracking-tight">Welcome back</h1>
        <p className="mt-1 text-sm text-muted">Sign in to your data workspace.</p>
        <form onSubmit={submit} className="glass mt-6 space-y-4 rounded-2xl p-6" aria-describedby={error ? "login-error" : undefined}>
          <div>
            <label htmlFor="username" className="mb-1.5 block text-xs font-medium text-muted">Username</label>
            <div className="relative"><User className="pointer-events-none absolute left-3 top-3 h-5 w-5 text-faint" />
              <input id="username" className={field} autoComplete="username" autoFocus required value={username} onChange={(e) => setUsername(e.target.value)} /></div>
          </div>
          <div>
            <label htmlFor="password" className="mb-1.5 block text-xs font-medium text-muted">Password</label>
            <div className="relative"><LockKeyhole className="pointer-events-none absolute left-3 top-3 h-5 w-5 text-faint" />
              <input id="password" type="password" className={field} autoComplete="current-password" required value={password} aria-invalid={!!error}
                onChange={(e) => setPassword(e.target.value)} /></div>
          </div>
          {error && <p id="login-error" role="alert" className="rounded-lg border border-danger/30 bg-danger/10 px-3 py-2 text-sm text-danger">{error}</p>}
          <Btn type="submit" variant="primary" className="w-full" loading={busy} disabled={!username || !password}>Sign in</Btn>
          <p className="text-2xs leading-relaxed text-faint">Admin access only. Sessions last 8 hours; data access is read-only.</p>
        </form>
      </motion.div>
    </main>
  );
}
