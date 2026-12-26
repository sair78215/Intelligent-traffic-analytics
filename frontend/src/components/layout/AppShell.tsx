import React, { useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import * as Tooltip from "@radix-ui/react-tooltip";
import {
  Activity,
  BarChart3,
  ChevronLeft,
  ChevronRight,
  FileSpreadsheet,
  History,
  Info,
  LayoutDashboard,
  LogOut,
  Menu,
  Monitor,
  Moon,
  Plus,
  ScanText,
  ScrollText,
  Settings,
  ShieldAlert,
  Sun,
  Users,
  Video,
  X,
} from "lucide-react";
import { BrandLogo } from "@/components/layout/Logo";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { useAuth } from "@/hooks/useAuth";
import { useTheme } from "@/hooks/useTheme";
import { cn } from "@/utils/cn";
import { getInitials } from "@/utils/format";

interface NavItem {
  label: string;
  to: string;
  icon: React.ComponentType<{ className?: string }>;
}

interface NavGroup {
  heading: string;
  items: NavItem[];
}

const OPERATOR_NAV: NavGroup[] = [
  {
    heading: "WORKSPACE",
    items: [
      { label: "Overview", to: "/dashboard", icon: LayoutDashboard },
      { label: "New Analysis", to: "/analysis/new", icon: Video },
      { label: "Analysis History", to: "/history", icon: History },
    ],
  },
  {
    heading: "INTELLIGENCE",
    items: [
      { label: "Traffic Analytics", to: "/analytics", icon: BarChart3 },
      { label: "Violations", to: "/violations", icon: ShieldAlert },
      { label: "Number Plates", to: "/plates", icon: ScanText },
    ],
  },
  {
    heading: "MANAGEMENT",
    items: [{ label: "Reports", to: "/reports", icon: FileSpreadsheet }],
  },
];

const ADMIN_NAV: NavGroup[] = [
  {
    heading: "WORKSPACE",
    items: [
      { label: "Admin Overview", to: "/admin", icon: LayoutDashboard },
      { label: "New Analysis", to: "/analysis/new", icon: Video },
      { label: "Analysis History", to: "/history", icon: History },
    ],
  },
  {
    heading: "INTELLIGENCE",
    items: [
      { label: "Traffic Analytics", to: "/analytics", icon: BarChart3 },
      { label: "Violation Review", to: "/violations", icon: ShieldAlert },
      { label: "Number Plates", to: "/plates", icon: ScanText },
    ],
  },
  {
    heading: "ADMINISTRATION",
    items: [
      { label: "User Management", to: "/admin/users", icon: Users },
      { label: "Detection Logs", to: "/admin/logs", icon: ScrollText },
      { label: "System Health", to: "/admin/health", icon: Activity },
    ],
  },
];

const BOTTOM_NAV: NavItem[] = [
  { label: "Settings", to: "/settings", icon: Settings },
  { label: "About Project", to: "/about", icon: Info },
];

const ROUTE_TITLES: Record<string, string> = {
  "/dashboard": "Dashboard Overview",
  "/admin": "Admin Overview",
  "/analysis/new": "New Analysis",
  "/history": "Analysis History",
  "/analytics": "Traffic Analytics",
  "/violations": "Violations & Review",
  "/plates": "Number Plates",
  "/reports": "Reports & Exports",
  "/admin/users": "User Management",
  "/admin/logs": "Detection Logs",
  "/admin/health": "System Health",
  "/settings": "Settings",
  "/about": "About Project",
};

export function AppShell() {
  const { user, logout } = useAuth();
  const { theme, setTheme } = useTheme();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();

  const isAdmin = user?.role === "admin";
  const navGroups = isAdmin ? ADMIN_NAV : OPERATOR_NAV;

  const pageTitle = location.pathname.startsWith("/analysis/") && location.pathname !== "/analysis/new"
    ? "Analysis Results"
    : ROUTE_TITLES[location.pathname] || "Workspace";

  const handleLogout = async () => {
    await logout();
    navigate("/login", { replace: true });
  };

  const renderNavLink = (item: NavItem, onSelect?: () => void) => {
    const Icon = item.icon;
    const linkEl = (
      <NavLink
        key={item.to}
        to={item.to}
        end={item.to === "/admin" || item.to === "/dashboard"}
        onClick={onSelect}
        className={({ isActive }) =>
          cn(
            "group flex items-center gap-3 rounded-control px-3 py-2 text-[13px] font-medium transition-colors duration-150",
            collapsed && "justify-center px-2",
            isActive
              ? "bg-primary/12 text-primary border border-primary/20"
              : "text-fg-secondary hover:bg-secondary hover:text-foreground border border-transparent"
          )
        }
      >
        <Icon className="h-[17px] w-[17px] shrink-0" />
        {!collapsed && <span className="truncate">{item.label}</span>}
      </NavLink>
    );

    if (!collapsed) return linkEl;
    return (
      <Tooltip.Root key={item.to}>
        <Tooltip.Trigger asChild>{linkEl}</Tooltip.Trigger>
        <Tooltip.Portal>
          <Tooltip.Content
            side="right"
            sideOffset={8}
            className="z-50 rounded-md border border-border bg-elevated px-2.5 py-1.5 text-xs font-medium text-foreground shadow-elevated"
          >
            {item.label}
          </Tooltip.Content>
        </Tooltip.Portal>
      </Tooltip.Root>
    );
  };

  const sidebarContent = (isMobile = false) => (
    <div className="flex h-full flex-col bg-sidebar border-r border-border">
      <div
        className={cn(
          "flex h-16 shrink-0 items-center border-b border-border px-4",
          collapsed && !isMobile ? "justify-center px-2" : "justify-between"
        )}
      >
        <Link to={isAdmin ? "/admin" : "/dashboard"} onClick={() => setMobileOpen(false)}>
          <BrandLogo compact={collapsed && !isMobile} />
        </Link>
        {isMobile ? (
          <button
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation"
            className="rounded-control p-1.5 text-fg-muted hover:bg-secondary hover:text-foreground"
          >
            <X className="h-4 w-4" />
          </button>
        ) : (
          !collapsed && (
            <button
              onClick={() => setCollapsed(true)}
              aria-label="Collapse sidebar"
              className="rounded-control p-1 text-fg-muted hover:bg-secondary hover:text-foreground"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>
          )
        )}
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-5" aria-label="Main navigation">
        {navGroups.map((group) => (
          <div key={group.heading} className="space-y-1">
            {(!collapsed || isMobile) && (
              <div className="px-3 pb-1 text-[10px] font-semibold uppercase tracking-wider text-fg-muted">
                {group.heading}
              </div>
            )}
            {group.items.map((item) => renderNavLink(item, () => setMobileOpen(false)))}
          </div>
        ))}
      </nav>

      <div className="border-t border-border px-3 py-3 space-y-1">
        {BOTTOM_NAV.map((item) => renderNavLink(item, () => setMobileOpen(false)))}
        {collapsed && !isMobile && (
          <button
            onClick={() => setCollapsed(false)}
            aria-label="Expand sidebar"
            className="flex w-full items-center justify-center rounded-control p-2 text-fg-muted hover:bg-secondary hover:text-foreground"
          >
            <ChevronRight className="h-4 w-4" />
          </button>
        )}
        <button
          onClick={handleLogout}
          className={cn(
            "flex w-full items-center gap-3 rounded-control px-3 py-2 text-[13px] font-medium text-fg-secondary transition-colors hover:bg-critical/10 hover:text-critical",
            collapsed && !isMobile && "justify-center px-2"
          )}
        >
          <LogOut className="h-[17px] w-[17px] shrink-0" />
          {(!collapsed || isMobile) && <span>Logout</span>}
        </button>
      </div>
    </div>
  );

  return (
    <Tooltip.Provider delayDuration={150}>
      <div className="flex min-h-screen bg-background text-foreground">
        {/* Desktop Sidebar */}
        <aside
          className={cn(
            "hidden lg:block shrink-0 transition-[width] duration-200 sticky top-0 h-screen",
            collapsed ? "w-[72px]" : "w-[240px]"
          )}
        >
          {sidebarContent(false)}
        </aside>

        {/* Mobile Drawer */}
        {mobileOpen && (
          <div className="fixed inset-0 z-50 flex lg:hidden">
            <div className="fixed inset-0 bg-black/60" onClick={() => setMobileOpen(false)} />
            <aside className="relative z-10 h-full w-[260px] max-w-[82vw]">{sidebarContent(true)}</aside>
          </div>
        )}

        {/* Main Content */}
        <div className="flex min-w-0 flex-1 flex-col">
          <header className="sticky top-0 z-30 flex h-16 shrink-0 items-center justify-between border-b border-border bg-background/90 px-4 backdrop-blur-sm sm:px-6">
            <div className="flex items-center gap-3 min-w-0">
              <button
                onClick={() => setMobileOpen(true)}
                aria-label="Open navigation"
                className="rounded-control p-2 text-fg-secondary hover:bg-secondary hover:text-foreground lg:hidden"
              >
                <Menu className="h-5 w-5" />
              </button>
              <div className="flex items-center gap-2 min-w-0 text-sm">
                <span className="hidden text-fg-muted sm:inline">
                  {isAdmin ? "Administration" : "Workspace"}
                </span>
                <span className="hidden text-fg-muted sm:inline">/</span>
                <span className="truncate font-medium text-foreground">{pageTitle}</span>
              </div>
            </div>

            <div className="flex items-center gap-2 sm:gap-3">
              {!["/analysis/new", "/history", "/dashboard", "/admin", "/analytics"].includes(location.pathname) &&
                !location.pathname.startsWith("/analysis/") && (
                  <Button size="sm" asChild className="hidden sm:inline-flex">
                    <Link to="/analysis/new">
                      <Plus className="h-3.5 w-3.5" />
                      New Analysis
                    </Link>
                  </Button>
                )}

              {/* Theme Selector */}
              <DropdownMenu.Root>
                <DropdownMenu.Trigger asChild>
                  <Button variant="ghost" size="icon" aria-label="Theme selector">
                    {theme === "dark" ? (
                      <Moon className="h-4 w-4" />
                    ) : theme === "light" ? (
                      <Sun className="h-4 w-4" />
                    ) : (
                      <Monitor className="h-4 w-4" />
                    )}
                  </Button>
                </DropdownMenu.Trigger>
                <DropdownMenu.Portal>
                  <DropdownMenu.Content
                    align="end"
                    sideOffset={6}
                    className="z-50 min-w-[140px] rounded-control border border-border bg-elevated p-1 shadow-elevated"
                  >
                    {[
                      { mode: "dark" as const, label: "Dark", icon: Moon },
                      { mode: "light" as const, label: "Light", icon: Sun },
                      { mode: "system" as const, label: "System", icon: Monitor },
                    ].map(({ mode, label, icon: Icon }) => (
                      <DropdownMenu.Item
                        key={mode}
                        onSelect={() => setTheme(mode)}
                        className={cn(
                          "flex cursor-pointer items-center gap-2 rounded-md px-2.5 py-1.5 text-xs outline-none hover:bg-secondary",
                          theme === mode ? "font-semibold text-primary" : "text-fg-secondary"
                        )}
                      >
                        <Icon className="h-3.5 w-3.5" />
                        {label}
                      </DropdownMenu.Item>
                    ))}
                  </DropdownMenu.Content>
                </DropdownMenu.Portal>
              </DropdownMenu.Root>

              {/* Profile Menu */}
              <DropdownMenu.Root>
                <DropdownMenu.Trigger asChild>
                  <button className="flex items-center gap-2.5 rounded-control border border-border bg-surface px-2.5 py-1.5 text-left transition-colors hover:bg-secondary">
                    <div className="flex h-7 w-7 items-center justify-center rounded-md bg-primary/15 text-[11px] font-semibold text-primary">
                      {getInitials(user?.username)}
                    </div>
                    <div className="hidden sm:block leading-tight">
                      <div className="text-xs font-medium text-foreground">{user?.username}</div>
                      <div className="text-[10px] text-fg-muted">
                        {isAdmin ? "Administrator" : "Traffic Operator"}
                      </div>
                    </div>
                  </button>
                </DropdownMenu.Trigger>
                <DropdownMenu.Portal>
                  <DropdownMenu.Content
                    align="end"
                    sideOffset={6}
                    className="z-50 min-w-[200px] rounded-control border border-border bg-elevated p-1.5 shadow-elevated"
                  >
                    <div className="px-2.5 py-2 border-b border-border mb-1">
                      <div className="text-xs font-semibold text-foreground">{user?.username}</div>
                      <div className="mt-1">
                        <Badge variant={isAdmin ? "ai" : "blue"}>
                          {isAdmin ? "Administrator" : "Traffic Operator"}
                        </Badge>
                      </div>
                    </div>
                    <DropdownMenu.Item
                      onSelect={() => navigate("/settings")}
                      className="flex cursor-pointer items-center gap-2 rounded-md px-2.5 py-1.5 text-xs text-fg-secondary outline-none hover:bg-secondary hover:text-foreground"
                    >
                      <Settings className="h-3.5 w-3.5" />
                      Settings
                    </DropdownMenu.Item>
                    <DropdownMenu.Item
                      onSelect={() => navigate("/about")}
                      className="flex cursor-pointer items-center gap-2 rounded-md px-2.5 py-1.5 text-xs text-fg-secondary outline-none hover:bg-secondary hover:text-foreground"
                    >
                      <Info className="h-3.5 w-3.5" />
                      About Project
                    </DropdownMenu.Item>
                    <DropdownMenu.Separator className="my-1 h-px bg-border" />
                    <DropdownMenu.Item
                      onSelect={handleLogout}
                      className="flex cursor-pointer items-center gap-2 rounded-md px-2.5 py-1.5 text-xs text-critical outline-none hover:bg-critical/10"
                    >
                      <LogOut className="h-3.5 w-3.5" />
                      Sign out
                    </DropdownMenu.Item>
                  </DropdownMenu.Content>
                </DropdownMenu.Portal>
              </DropdownMenu.Root>
            </div>
          </header>

          <main className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-6 sm:px-6 lg:px-8">
            <Outlet />
          </main>
        </div>
      </div>
    </Tooltip.Provider>
  );
}
