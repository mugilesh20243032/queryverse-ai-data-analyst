import { lazy, Suspense } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AnimatePresence, MotionConfig, motion } from "framer-motion";
import { BrowserRouter, Navigate, Route, Routes, useLocation, useParams } from "react-router-dom";
import { ApiError, ToastProvider } from "../shared";
import { useEffects } from "../lib/effects";
import { AppShell } from "../ui/Shell";
import { AuthProvider, RequireAuth } from "./auth";
import { ErrorBoundary } from "./ErrorBoundary";
import Landing from "../pages/Landing";
import Login from "../pages/Login";

// Route-level code splitting: each page (and its heavy deps: Monaco, Three.js) loads on first visit.
const Overview = lazy(() => import("../pages/Overview"));
const Studio = lazy(() => import("../pages/Studio"));
const SchemaExplorer = lazy(() => import("../pages/SchemaExplorer"));
const DataBrowser = lazy(() => import("../pages/DataBrowser"));
const History = lazy(() => import("../pages/History"));
const AgentMonitor = lazy(() => import("../pages/AgentMonitor"));
const Analytics = lazy(() => import("../pages/Analytics"));
const Databases = lazy(() => import("../pages/Databases"));
const Settings = lazy(() => import("../pages/Settings"));

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 3_000, refetchOnWindowFocus: false,
      retry: (n, e) => n < 2 && !(e instanceof ApiError && e.status >= 400 && e.status < 500) },
  },
});

function PageLoading() {
  return <div className="space-y-4"><div className="shimmer h-8 w-64 rounded-lg bg-surface/60" /><div className="shimmer h-64 rounded-xl bg-surface/40" /></div>;
}

function Section() {
  const location = useLocation();
  const { reduced } = useEffects();
  const key = location.pathname.split("/").slice(0, 3).join("/");
  return (
    <AnimatePresence mode="wait">
      <motion.div key={key} initial={reduced ? false : { opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={reduced ? undefined : { opacity: 0, y: -6 }}
        transition={{ duration: 0.32, ease: [0.22, 1, 0.36, 1] }}>
        <ErrorBoundary>
          <Suspense fallback={<PageLoading />}>
            <Routes location={location}>
              <Route index element={<Overview />} />
              <Route path="studio" element={<Studio />} />
              <Route path="studio/:cid" element={<Studio />} />
              <Route path="schema" element={<SchemaExplorer />} />
              <Route path="data" element={<DataBrowser />} />
              <Route path="history" element={<History />} />
              <Route path="agents" element={<AgentMonitor />} />
              <Route path="agents/:id" element={<AgentMonitor />} />
              <Route path="analytics" element={<Analytics />} />
              <Route path="analytics/:id" element={<Analytics />} />
              <Route path="databases" element={<Databases />} />
              <Route path="settings" element={<Settings />} />
              <Route path="*" element={<Navigate to="/app" replace />} />
            </Routes>
          </Suspense>
        </ErrorBoundary>
      </motion.div>
    </AnimatePresence>
  );
}

// links from before the redesign keep working
function LegacyChat() { const { cid } = useParams(); return <Navigate to={`/app/studio/${cid}`} replace />; }
function LegacyAnalysis() { const { id } = useParams(); return <Navigate to={`/app/agents/${id}`} replace />; }

export default function App() {
  return (
    <MotionConfig reducedMotion="user">
      <QueryClientProvider client={queryClient}>
        <ToastProvider>
          <BrowserRouter>
            <AuthProvider>
              <Routes>
                <Route path="/" element={<Landing />} />
                <Route path="/login" element={<Login />} />
                <Route path="/app/*" element={<RequireAuth><AppShell><Section /></AppShell></RequireAuth>} />
                <Route path="/c/:cid" element={<LegacyChat />} />
                <Route path="/analysis/:id" element={<LegacyAnalysis />} />
                <Route path="/history" element={<Navigate to="/app/history" replace />} />
                <Route path="/dataset" element={<Navigate to="/app/databases" replace />} />
                <Route path="*" element={<Navigate to="/" replace />} />
              </Routes>
            </AuthProvider>
          </BrowserRouter>
        </ToastProvider>
      </QueryClientProvider>
    </MotionConfig>
  );
}
