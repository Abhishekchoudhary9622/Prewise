"use client";

import {
  Activity,
  BarChart3,
  CalendarCheck,
  LayoutDashboard,
  Moon,
  Search,
  Send,
  ShieldAlert,
  Sun,
  User,
  Users,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useTheme } from "next-themes";
import { type ReactNode, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";

const NAV_ITEMS = [
  { href: "/", label: "Overview", code: "01", icon: LayoutDashboard, group: "Operations" },
  { href: "/leads", label: "Leads", code: "02", icon: Users, group: "Operations" },
  { href: "/reviews", label: "Human Review", code: "03", icon: ShieldAlert, group: "Operations" },
  { href: "/meetings", label: "Meetings", code: "04", icon: CalendarCheck, group: "Operations" },
  { href: "/evaluations", label: "Evaluations", code: "05", icon: BarChart3, group: "Observability" },
  { href: "/audit", label: "Audit & Activity", code: "06", icon: Activity, group: "Observability" },
  { href: "/intake", label: "Intake Simulator", code: "07", icon: Send, group: "Tools" },
];

function getBreadcrumbs(pathname: string): { section: string; page: string } {
  if (pathname === "/") return { section: "Operations", page: "Overview" };
  if (pathname.startsWith("/leads/")) return { section: "Leads", page: "Intelligence Workspace" };
  const found = NAV_ITEMS.find((i) => i.href !== "/" && pathname.startsWith(i.href));
  return found ? { section: found.group, page: found.label } : { section: "Operations", page: "Workspace" };
}

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { theme, setTheme } = useTheme();
  const [mounted, setMounted] = useState(false);
  const [cmdOpen, setCmdOpen] = useState(false);
  const [cmdQuery, setCmdQuery] = useState("");
  const [health, setHealth] = useState<{
    status: string;
    storage_backend: string;
    model_provider: string;
    model_name: string;
    demo_auth_bypass: boolean;
  } | null>(null);

  useEffect(() => {
    setMounted(true);
    api
      .health()
      .then((h) => setHealth(h))
      .catch(() => setHealth(null));
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCmdOpen((v) => !v);
      } else if (e.key === "Escape") {
        setCmdOpen(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const filteredCmds = useMemo(() => {
    const q = cmdQuery.trim().toLowerCase();
    return NAV_ITEMS.filter(
      (i) => !q || i.label.toLowerCase().includes(q) || i.group.toLowerCase().includes(q) || i.code.includes(q)
    );
  }, [cmdQuery]);

  const crumbs = getBreadcrumbs(pathname);
  const groups = ["Operations", "Observability", "Tools"];
  const envLabel = health
    ? `${health.storage_backend} / ${health.model_provider === "fake" ? "offline" : "live"}`
    : "api offline";

  return (
    <div className="min-h-screen bg-canvas text-ink">
      <div className="grain-overlay" aria-hidden="true" />
      <div className="flex min-h-screen">
        {/* Sidebar */}
        <aside className="hidden w-[236px] shrink-0 flex-col border-r border-border bg-card lg:flex">
          <Link
            href="/"
            className="flex h-14 items-center gap-2.5 border-b border-border px-5 transition hover:bg-surface/40"
          >
            <span className="flex h-5 w-5 items-center justify-center rounded-[2px] bg-[#171917] dark:bg-lime">
              <span className="h-2 w-2 rounded-[1px] bg-lime dark:bg-[#171917]" />
            </span>
            <span className="text-[13px] font-semibold tracking-tight text-ink">
              PREWISE
              <span className="mx-1.5 font-mono font-normal text-ink-subtle">/</span>
              <span className="font-normal text-ink-muted">LeadOS</span>
            </span>
          </Link>

          <nav className="flex-1 divide-y divide-border px-3 py-3" aria-label="Main navigation">
            {groups.map((group) => (
              <div key={group} className="py-3 first:pt-1">
                <div className="mb-2 px-2 font-mono text-[10px] uppercase tracking-[0.14em] text-ink-subtle">
                  {group}
                </div>
                <div className="space-y-0.5">
                  {NAV_ITEMS.filter((i) => i.group === group).map((item) => {
                    const active = item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
                    const Icon = item.icon;
                    return (
                      <Link
                        key={item.href}
                        href={item.href}
                        className={cn(
                          "group flex items-center justify-between rounded-control px-2 py-1.5 text-[13px] transition-colors",
                          active
                            ? "bg-[#171917] text-[#F1F0EC] dark:bg-surface dark:text-ink"
                            : "text-ink-muted hover:bg-surface hover:text-ink"
                        )}
                      >
                        <span className="flex items-center gap-2.5">
                          <Icon
                            className={cn(
                              "h-3.5 w-3.5 transition-colors",
                              active ? "text-lime" : "text-ink-subtle group-hover:text-ink"
                            )}
                          />
                          <span className="font-medium tracking-tight">{item.label}</span>
                        </span>
                        <span
                          className={cn(
                            "font-mono text-[9px] tabular-nums",
                            active ? "text-lime/80" : "text-ink-subtle"
                          )}
                        >
                          {item.code}
                        </span>
                      </Link>
                    );
                  })}
                </div>
              </div>
            ))}
          </nav>

          {/* Bottom technical dock */}
          <div className="divide-y divide-border border-t border-border bg-surface/40">
            <div className="px-4 py-3">
              <div className="flex items-center justify-between">
                <span className="font-mono text-[10px] uppercase tracking-wider text-ink-subtle">
                  System
                </span>
                <span className="flex items-center gap-1.5 font-mono text-[10px] uppercase text-ink">
                  <span
                    className={cn(
                      "h-1.5 w-1.5 rounded-full",
                      health ? "bg-lime ring-2 ring-[#171917]/20 dark:ring-lime/20" : "bg-red-500"
                    )}
                  />
                  {health ? health.status : "offline"}
                </span>
              </div>
              <div className="mt-1.5 flex items-center justify-between font-mono text-[10px] text-ink-muted">
                <span>Env</span>
                <span className="truncate uppercase">{envLabel}</span>
              </div>
              {health ? (
                <div className="mt-1 truncate font-mono text-[9px] text-ink-subtle">
                  {health.model_name}
                </div>
              ) : null}
            </div>

            <div className="flex items-center justify-between px-4 py-2.5">
              <div className="flex min-w-0 items-center gap-2">
                <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-control border border-border-strong bg-card text-ink-muted">
                  <User className="h-3 w-3" />
                </span>
                <div className="min-w-0">
                  <div className="truncate text-[11px] font-medium text-ink">
                    {health?.demo_auth_bypass ? "Demo Operator" : "Operator"}
                  </div>
                  <div className="font-mono text-[9px] uppercase text-ink-subtle">
                    {health?.demo_auth_bypass ? "local admin" : "authenticated"}
                  </div>
                </div>
              </div>
              {mounted ? (
                <button
                  type="button"
                  aria-label="Toggle color theme"
                  title="Toggle light/dark theme"
                  onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
                  className="flex h-7 w-7 items-center justify-center rounded-control border border-border bg-card text-ink-muted transition hover:border-border-strong hover:text-ink"
                >
                  {theme === "dark" ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
                </button>
              ) : null}
            </div>
          </div>
        </aside>

        {/* Main Workspace */}
        <div className="flex min-w-0 flex-1 flex-col">
          <header className="sticky top-0 z-20 flex h-14 items-center justify-between border-b border-border bg-canvas/95 px-4 backdrop-blur-sm sm:px-8">
            <div className="flex items-center gap-3 min-w-0">
              <Link href="/" className="flex items-center gap-2 lg:hidden">
                <span className="flex h-5 w-5 items-center justify-center rounded-[2px] bg-[#171917] dark:bg-lime">
                  <span className="h-2 w-2 rounded-[1px] bg-lime dark:bg-[#171917]" />
                </span>
                <span className="text-xs font-semibold tracking-tight">PREWISE</span>
              </Link>
              <div className="hidden items-center gap-2 font-mono text-[11px] text-ink-subtle sm:flex">
                <span className="uppercase tracking-wider">{crumbs.section}</span>
                <span>/</span>
                <span className="font-medium uppercase tracking-wider text-ink">{crumbs.page}</span>
              </div>
              <span className="hidden rounded-control border border-border-strong bg-surface px-1.5 py-0.5 font-mono text-[9px] uppercase tracking-wider text-ink-muted md:inline-flex">
                {envLabel}
              </span>
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setCmdOpen(true)}
                className="flex h-8 items-center gap-3 rounded-control border border-border-strong bg-card px-2.5 text-xs text-ink-subtle transition hover:border-ink/40 hover:text-ink"
              >
                <span className="flex items-center gap-1.5">
                  <Search className="h-3.5 w-3.5" />
                  <span className="hidden sm:inline">Search workspace...</span>
                </span>
                <kbd className="rounded-[2px] border border-border bg-surface px-1.5 py-0.5 font-mono text-[9px] text-ink-muted">
                  ⌘K
                </kbd>
              </button>
              <Link
                href="/intake"
                className="group hidden h-8 items-center gap-1.5 rounded-control bg-lime px-3 font-mono text-[11px] font-medium uppercase tracking-wide text-lime-ink transition hover:bg-lime-hover sm:inline-flex"
              >
                + Simulate <span className="cta-arrow-x">→</span>
              </Link>
              {mounted ? (
                <button
                  type="button"
                  aria-label="Toggle color theme"
                  onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
                  className="flex h-8 w-8 items-center justify-center rounded-control border border-border bg-card text-ink-muted lg:hidden"
                >
                  {theme === "dark" ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
                </button>
              ) : null}
            </div>
          </header>

          {/* Mobile compact nav */}
          <div className="flex gap-1 overflow-x-auto border-b border-border bg-card px-3 py-2 lg:hidden">
            {NAV_ITEMS.map((item) => {
              const active = item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn(
                    "whitespace-nowrap rounded-control px-2.5 py-1 font-mono text-[10px] uppercase tracking-wide",
                    active ? "bg-[#171917] text-lime dark:bg-lime dark:text-[#171917]" : "text-ink-muted"
                  )}
                >
                  {item.label}
                </Link>
              );
            })}
          </div>

          <main
            key={pathname}
            className="mx-auto w-full max-w-[1320px] flex-1 px-4 py-7 animate-content-in sm:px-8 sm:py-9"
          >
            {children}
          </main>
        </div>
      </div>

      {/* Keyboard-first Command Palette */}
      {cmdOpen ? (
        <div
          className="fixed inset-0 z-50 flex items-start justify-center bg-[#171917]/50 px-4 pt-24 backdrop-blur-[1px]"
          onClick={() => setCmdOpen(false)}
          role="dialog"
          aria-modal="true"
          aria-label="Command palette"
        >
          <div
            className="w-full max-w-md overflow-hidden rounded-panel border border-panel-border bg-panel text-panel-ink animate-cmd-in"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center gap-2.5 border-b border-panel-border px-4 py-3">
              <Search className="h-3.5 w-3.5 text-lime" />
              <input
                autoFocus
                value={cmdQuery}
                onChange={(e) => setCmdQuery(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && filteredCmds[0]) {
                    setCmdOpen(false);
                    setCmdQuery("");
                    router.push(filteredCmds[0].href);
                  }
                }}
                placeholder="Jump to module..."
                className="w-full bg-transparent font-mono text-xs text-panel-ink outline-none placeholder:text-panel-muted"
              />
              <button
                type="button"
                aria-label="Close command palette"
                onClick={() => setCmdOpen(false)}
                className="text-panel-muted hover:text-panel-ink"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="max-h-80 overflow-y-auto p-1.5">
              {filteredCmds.length === 0 ? (
                <div className="px-3 py-6 text-center font-mono text-[11px] text-panel-muted">
                  No matching modules.
                </div>
              ) : (
                filteredCmds.map((item) => {
                  const Icon = item.icon;
                  return (
                    <button
                      key={item.href}
                      type="button"
                      onClick={() => {
                        setCmdOpen(false);
                        setCmdQuery("");
                        router.push(item.href);
                      }}
                      className="flex w-full items-center justify-between rounded-control px-3 py-2 text-left text-xs text-panel-ink transition hover:bg-panel-elevated"
                    >
                      <span className="flex items-center gap-2.5">
                        <span className="font-mono text-[10px] text-lime">{item.code}</span>
                        <Icon className="h-3.5 w-3.5 text-panel-muted" />
                        <span>{item.label}</span>
                      </span>
                      <span className="font-mono text-[9px] uppercase tracking-wider text-panel-muted">
                        {item.group}
                      </span>
                    </button>
                  );
                })
              )}
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
