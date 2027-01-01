import {
  Boxes,
  ChevronLeft,
  ChevronRight,
  Command,
  FileText,
  LayoutDashboard,
  ListFilter,
  Plus,
  ScanSearch,
  Search,
  Settings,
  SlidersHorizontal,
} from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { useLocalStorage } from "@/hooks/useLocalStorage";
import { useApplyTheme, useGeneralPreferences } from "@/hooks/usePreferences";

const primaryNav = [
  { to: "/", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/investigations/new", label: "New Investigation", icon: Plus, end: true },
  { to: "/investigations", label: "Investigations", icon: ListFilter, end: false },
  { to: "/entities", label: "Entities", icon: Boxes, end: false },
  { to: "/reports", label: "Reports", icon: FileText, end: false },
];

const settingsNav = [
  { to: "/settings/modules", label: "Modules & Providers", icon: SlidersHorizontal },
  { to: "/settings/general", label: "General", icon: Settings },
];

export function AppShell() {
  const [collapsed, setCollapsed] = useLocalStorage("osint.sidebar.collapsed", false);
  const [preferences] = useGeneralPreferences();
  useApplyTheme(preferences.theme);
  const [search, setSearch] = useState("");
  const [health, setHealth] = useState<"checking" | "ok" | "down">("checking");
  const searchRef = useRef<HTMLInputElement>(null);
  const navigate = useNavigate();
  const location = useLocation();

  useEffect(() => {
    let active = true;
    const check = () => {
      api
        .health()
        .then(() => active && setHealth("ok"))
        .catch(() => active && setHealth("down"));
    };
    void check();
    const interval = window.setInterval(check, 30000);
    const onFocus = () => void check();
    window.addEventListener("focus", onFocus);
    return () => {
      active = false;
      window.clearInterval(interval);
      window.removeEventListener("focus", onFocus);
    };
  }, []);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        searchRef.current?.focus();
        searchRef.current?.select();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  useEffect(() => {
    if (location.pathname === "/investigations") {
      const params = new URLSearchParams(location.search);
      setSearch(params.get("q") ?? "");
    } else {
      setSearch("");
    }
  }, [location.pathname, location.search]);

  function handleSearch(event: FormEvent) {
    event.preventDefault();
    const query = search.trim();
    navigate(query ? `/investigations?q=${encodeURIComponent(query)}` : "/investigations");
  }

  const navItemClass = (active: boolean) =>
    cn(
      "group relative flex h-8 items-center gap-2.5 rounded px-2.5 text-[13px] transition-colors",
      active
        ? "bg-accent-soft font-medium text-accent"
        : "text-muted hover:bg-surfaceMuted hover:text-foreground",
      collapsed && "justify-center px-0",
    );

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      <aside
        className={cn(
          "sticky top-0 z-30 flex h-screen shrink-0 flex-col border-r border-border bg-surface transition-[width] duration-150",
          collapsed ? "w-[56px]" : "w-[224px]",
        )}
      >
        <div
          className={cn(
            "flex h-[52px] items-center gap-2.5 border-b border-border px-4",
            collapsed && "justify-center px-0",
          )}
        >
          <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded bg-accent text-accent-foreground">
            <ScanSearch size={14} aria-hidden />
          </span>
          {!collapsed ? (
            <div className="min-w-0 leading-tight">
              <div className="truncate text-[13px] font-semibold tracking-tight">Bedrock</div>
              <div className="truncate font-mono text-[9px] uppercase tracking-[0.12em] text-muted">
                OSINT Workspace
              </div>
            </div>
          ) : null}
        </div>

        <nav className="scrollbar-thin flex-1 overflow-y-auto px-2 py-3" aria-label="Primary">
          <div
            className={cn(
              "mb-1.5 px-2 font-mono text-[10px] font-medium uppercase tracking-[0.1em] text-muted/80",
              collapsed && "sr-only",
            )}
          >
            Workspace
          </div>
          <div className="space-y-0.5">
            {primaryNav.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.end}
                  title={collapsed ? item.label : undefined}
                  aria-label={collapsed ? item.label : undefined}
                  className={({ isActive }) => {
                    const active =
                      item.to === "/investigations"
                        ? isActive && location.pathname !== "/investigations/new"
                        : isActive;
                    return navItemClass(active);
                  }}
                >
                  {({ isActive }) => {
                    const active =
                      item.to === "/investigations"
                        ? isActive && location.pathname !== "/investigations/new"
                        : isActive;
                    return (
                      <>
                        {active ? (
                          <span className="absolute left-0 top-1.5 h-5 w-0.5 rounded-r bg-accent" />
                        ) : null}
                        <Icon size={15} className="shrink-0" aria-hidden />
                        <span className={cn("truncate", collapsed && "hidden")}>{item.label}</span>
                      </>
                    );
                  }}
                </NavLink>
              );
            })}
          </div>

          <div
            className={cn(
              "mb-1.5 mt-5 px-2 font-mono text-[10px] font-medium uppercase tracking-[0.1em] text-muted/80",
              collapsed && "sr-only",
            )}
          >
            Configure
          </div>
          <div className="space-y-0.5">
            {settingsNav.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  title={collapsed ? item.label : undefined}
                  aria-label={collapsed ? item.label : undefined}
                  className={({ isActive }) => navItemClass(isActive)}
                >
                  <Icon size={15} className="shrink-0" aria-hidden />
                  <span className={cn("truncate", collapsed && "hidden")}>{item.label}</span>
                </NavLink>
              );
            })}
          </div>
        </nav>

        <div className="border-t border-border p-2">
          <div
            className={cn(
              "mb-2 flex items-center gap-2 rounded px-2 py-1.5 text-[11px]",
              collapsed && "justify-center px-0",
            )}
            title={
              health === "ok"
                ? "API health: operational"
                : health === "down"
                  ? "API health: unreachable"
                  : "Checking API health"
            }
          >
            <span
              className={cn(
                "h-1.5 w-1.5 shrink-0 rounded-full",
                health === "ok"
                  ? "bg-success"
                  : health === "down"
                    ? "bg-danger"
                    : "animate-pulse bg-muted",
              )}
            />
            {!collapsed ? (
              <span className="text-muted">
                API {health === "ok" ? "connected" : health === "down" ? "offline" : "checking…"}
              </span>
            ) : null}
          </div>
          <button
            type="button"
            onClick={() => setCollapsed((value) => !value)}
            className={cn(
              "flex h-7 w-full items-center gap-2 rounded px-2 text-[12px] text-muted hover:bg-surfaceMuted hover:text-foreground",
              collapsed && "justify-center px-0",
            )}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <ChevronRight size={14} /> : <ChevronLeft size={14} />}
            {!collapsed ? <span>Collapse</span> : null}
          </button>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-[52px] items-center justify-between gap-4 border-b border-border bg-surface/95 px-4 backdrop-blur lg:px-6">
          <form onSubmit={handleSearch} className="relative w-full max-w-md" role="search">
            <Search
              size={14}
              className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-muted"
              aria-hidden
            />
            <input
              ref={searchRef}
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search investigations…"
              aria-label="Search investigations"
              aria-keyshortcuts="Control+K Meta+K"
              autoComplete="off"
              title="Search investigations (Ctrl/⌘ + K)"
              className="h-8 w-full rounded border border-border bg-background pl-8 pr-12 text-[13px] text-foreground placeholder:text-muted/80 focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20"
            />
            <span className="pointer-events-none absolute right-2 top-1/2 hidden -translate-y-1/2 items-center gap-0.5 rounded border border-border bg-surface px-1.5 py-0.5 font-mono text-[10px] text-muted sm:flex">
              <Command size={10} aria-hidden />K
            </span>
          </form>

          <div className="flex shrink-0 items-center gap-3">
            <div
              className="hidden items-center gap-1.5 rounded border border-border bg-background px-2 py-1 text-[12px] text-muted md:flex"
              title={
                health === "ok"
                  ? "API health: operational"
                  : health === "down"
                    ? "API health: unreachable"
                    : "Checking API health"
              }
            >
              <span
                className={cn(
                  "h-1.5 w-1.5 rounded-full",
                  health === "ok"
                    ? "bg-success"
                    : health === "down"
                      ? "bg-danger"
                      : "animate-pulse bg-muted",
                )}
                aria-hidden
              />
              {health === "ok" ? "Local workspace" : health === "down" ? "API offline" : "Checking API"}
            </div>
            <div className="h-5 w-px bg-border" aria-hidden />
            <div className="flex items-center gap-2">
              <div
                className="flex h-7 w-7 items-center justify-center rounded-full border border-border bg-surfaceMuted text-[11px] font-semibold text-foreground"
                title="Local analyst profile"
              >
                AN
              </div>
              <div className="hidden leading-tight lg:block">
                <div className="text-[12px] font-medium">Analyst</div>
                <div className="text-[10px] text-muted">Restricted workspace</div>
              </div>
            </div>
          </div>
        </header>

        <main className="min-w-0 flex-1 px-4 py-5 lg:px-6 lg:py-6">
          <div className="mx-auto w-full max-w-[1440px]">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
