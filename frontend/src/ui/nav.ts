import { Activity, BarChart3, Database, History, LayoutDashboard, Network, Settings, Sheet, TerminalSquare, type LucideIcon } from "lucide-react";

export interface NavEntry { to: string; label: string; icon: LucideIcon; hint: string }

export const NAV: NavEntry[] = [
  { to: "/app", label: "Overview", icon: LayoutDashboard, hint: "Command center: status, metrics, data universe" },
  { to: "/app/studio", label: "Query Studio", icon: TerminalSquare, hint: "Ask in plain English, inspect SQL and results" },
  { to: "/app/schema", label: "Schema Explorer", icon: Network, hint: "Tables and relationships in 3D" },
  { to: "/app/data", label: "Data Browser", icon: Sheet, hint: "Tables, keys and rows; find which table holds a value" },
  { to: "/app/history", label: "Query History", icon: History, hint: "Every question, re-run and favourites" },
  { to: "/app/agents", label: "AI Agent Monitor", icon: Activity, hint: "Workflow, steps, timings, logs" },
  { to: "/app/analytics", label: "Analytics Studio", icon: BarChart3, hint: "Build charts from real query results" },
  { to: "/app/databases", label: "Database Manager", icon: Database, hint: "Connection, schema and limits" },
  { to: "/app/settings", label: "Settings", icon: Settings, hint: "Effects, editor, account" },
];

export function navFor(pathname: string): NavEntry {
  const exact = NAV.find((n) => n.to === pathname);
  if (exact) return exact;
  return [...NAV].sort((a, b) => b.to.length - a.to.length).find((n) => n.to !== "/app" && pathname.startsWith(n.to)) ?? NAV[0];
}
