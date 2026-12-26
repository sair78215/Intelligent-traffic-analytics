import React from "react";
import { useQuery } from "@tanstack/react-query";
import { Monitor, Moon, Shield, Sun } from "lucide-react";
import { PageHeader } from "@/components/feedback/StatePanels";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { BRANDING } from "@/config/branding";
import { useAuth } from "@/hooks/useAuth";
import { useTheme, type ThemeMode } from "@/hooks/useTheme";
import { api } from "@/services/api";
import { cn } from "@/utils/cn";

export function SettingsPage() {
  const { user } = useAuth();
  const { theme, setTheme } = useTheme();
  const metaQuery = useQuery({ queryKey: ["meta"], queryFn: api.getMeta });

  const options: Array<{ mode: ThemeMode; label: string; desc: string; icon: React.ComponentType<{ className?: string }> }> = [
    { mode: "dark", label: "Dark", desc: "Recommended for monitoring workstations", icon: Moon },
    { mode: "light", label: "Light", desc: "High-contrast mode for bright projectors", icon: Sun },
    { mode: "system", label: "System", desc: "Follow your operating system theme", icon: Monitor },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Settings"
        subtitle="Manage your local display preferences and view active account and server configuration."
      />

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Profile</CardTitle>
            <CardDescription>Verified server-side identity</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <div className="flex items-center justify-between rounded-lg border border-border bg-secondary/35 px-4 py-3">
              <span className="text-fg-secondary">Username</span>
              <span className="font-mono font-semibold text-foreground">{user?.username}</span>
            </div>
            <div className="flex items-center justify-between rounded-lg border border-border bg-secondary/35 px-4 py-3">
              <span className="text-fg-secondary">Role</span>
              <Badge variant={user?.role === "admin" ? "ai" : "blue"}>
                {user?.role === "admin" ? "System Administrator" : "Traffic Operator"}
              </Badge>
            </div>
            <div className="flex items-start gap-2.5 rounded-lg border border-border bg-secondary/20 p-3 text-xs text-fg-muted">
              <Shield className="mt-0.5 h-4 w-4 shrink-0 text-primary" />
              <p>
                Authentication uses salted <code className="font-mono">scrypt</code> password hashing
                and signed <code className="font-mono">HttpOnly</code> session cookies. Password resets
                are managed by your system administrator (
                <a
                  href={`mailto:${BRANDING.adminContactEmail}`}
                  className="font-medium text-primary hover:underline"
                >
                  {BRANDING.adminContactEmail}
                </a>
                ).
              </p>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Appearance</CardTitle>
            <CardDescription>Saved locally in your browser</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2.5">
            {options.map(({ mode, label, desc, icon: Icon }) => (
              <button
                key={mode}
                aria-pressed={theme === mode}
                onClick={() => setTheme(mode)}
                className={cn(
                  "flex w-full items-center gap-3 rounded-lg border px-4 py-3 text-left transition-colors",
                  theme === mode
                    ? "border-primary bg-primary/10 text-foreground"
                    : "border-border bg-secondary/30 text-fg-secondary hover:bg-secondary/50"
                )}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <div>
                  <div className="text-sm font-medium">{label}</div>
                  <div className="text-xs text-fg-muted">{desc}</div>
                </div>
              </button>
            ))}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Active Server Defaults (Read-Only)</CardTitle>
          <CardDescription>Configured on the backend via environment variables (.env)</CardDescription>
        </CardHeader>
        <CardContent className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 text-xs">
          {[
            { label: "Max Upload Size", value: `${metaQuery.data?.max_upload_mb ?? 200} MB` },
            { label: "Default Speed Limit", value: `${metaQuery.data?.default_speed_limit_kmh ?? 60} km/h` },
            { label: "ANPR Mode", value: (metaQuery.data?.anpr_mode || "v2").toUpperCase() },
            { label: "Public Registration", value: metaQuery.data?.public_registration_enabled ? "Enabled" : "Disabled" },
          ].map((item) => (
            <div key={item.label} className="rounded-lg border border-border bg-secondary/35 p-3">
              <div className="text-fg-muted">{item.label}</div>
              <div className="mt-1 font-mono font-semibold text-foreground">{item.value}</div>
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}
