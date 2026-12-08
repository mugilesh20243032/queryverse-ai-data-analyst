import { createContext, useCallback, useContext, useEffect, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Navigate, useLocation } from "react-router-dom";
import { ApiError, Spinner } from "../shared";
import { api, onUnauthorized, setCsrf } from "../services/api";
import type { Me } from "../types/api";

interface AuthCtx { me: Me | null; loading: boolean; signIn: (u: string, p: string) => Promise<void>; signOut: () => Promise<void> }
const Ctx = createContext<AuthCtx | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const me = useQuery({
    queryKey: ["me"], staleTime: Infinity, retry: false,
    queryFn: async () => {
      try {
        const m = await api.me();
        setCsrf(m.csrf_token);
        return m;
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) return null;
        throw e;
      }
    },
  });

  useEffect(() => onUnauthorized(() => { setCsrf(null); qc.setQueryData(["me"], null); }), [qc]);

  const signIn = useCallback(async (username: string, password: string) => {
    const m = await api.login(username, password);
    setCsrf(m.csrf_token);
    qc.setQueryData(["me"], m);
  }, [qc]);

  const signOut = useCallback(async () => {
    try { await api.logout(); } finally {
      setCsrf(null);
      // set the session to null FIRST (the auth guard observes this query), then drop every other cached answer.
      // qc.clear() would detach the guard's observer and the page would never notice the sign-out.
      qc.setQueryData(["me"], null);
      qc.removeQueries({ predicate: (q) => q.queryKey[0] !== "me" });
    }
  }, [qc]);

  return <Ctx.Provider value={{ me: me.data ?? null, loading: me.isLoading, signIn, signOut }}>{children}</Ctx.Provider>;
}

export function useAuth(): AuthCtx {
  const c = useContext(Ctx);
  if (!c) throw new Error("useAuth outside AuthProvider");
  return c;
}

export function RequireAuth({ children }: { children: ReactNode }) {
  const { me, loading } = useAuth();
  const location = useLocation();
  if (loading) return <div className="grid min-h-screen place-items-center bg-bg text-muted"><Spinner /></div>;
  if (!me) return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  return <>{children}</>;
}
