import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import {
  ArrowRight,
  BarChart3,
  Eye,
  EyeOff,
  Loader2,
  Lock,
  Scan,
  ShieldAlert,
  User,
} from "lucide-react";
import heroTraffic from "@/assets/hero-traffic.jpg";
import { BrandLogo } from "@/components/layout/Logo";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/input";
import { BRANDING } from "@/config/branding";
import { useAuth } from "@/hooks/useAuth";
import { ApiError } from "@/services/api";

const loginSchema = z.object({
  username: z.string().trim().min(1, "Enter your username."),
  password: z.string().min(1, "Enter your password."),
});

type LoginValues = z.infer<typeof loginSchema>;

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [showPassword, setShowPassword] = useState(false);
  const [serverError, setServerError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { username: "", password: "" },
  });

  const onSubmit = async (values: LoginValues) => {
    setServerError(null);
    try {
      const user = await login(values.username, values.password);
      navigate(user.role === "admin" ? "/admin" : "/dashboard", { replace: true });
    } catch (err) {
      if (err instanceof ApiError) {
        setServerError(err.message);
      } else {
        setServerError("Unable to reach the authentication server. Please try again.");
      }
    }
  };

  return (
    <div className="min-h-screen w-full bg-[#0B0F17] text-[#F1F5F9] lg:grid lg:h-screen lg:grid-cols-[58fr_42fr] lg:overflow-hidden">
      {/* LEFT SECTION — PRODUCT IDENTITY & TRAFFIC VISUAL */}
      <section className="relative flex flex-col justify-between overflow-hidden bg-[#0F1420] px-6 py-6 sm:px-10 lg:px-12 lg:py-9">
        <img
          src={heroTraffic}
          alt="Elevated multilane urban traffic corridor"
          className="absolute inset-0 h-full w-full object-cover object-center opacity-60"
        />
        {/* Controlled navy gradient scrim for crisp readability */}
        <div
          className="absolute inset-0"
          style={{
            background:
              "linear-gradient(180deg, rgba(11,15,23,0.78) 0%, rgba(11,15,23,0.42) 45%, rgba(11,15,23,0.92) 100%)",
          }}
        />

        {/* Minimalist geometric demonstration CV bounding overlays (SVG, clearly labeled) */}
        <svg
          viewBox="0 0 1000 1000"
          preserveAspectRatio="xMidYMid slice"
          className="pointer-events-none absolute inset-0 hidden h-full w-full opacity-75 lg:block"
          aria-hidden="true"
        >
          {/* Car detection bracket */}
          <rect x="470" y="420" width="95" height="105" rx="4" fill="rgba(34,197,94,0.06)" stroke="#22C55E" strokeWidth="2" />
          <rect x="470" y="394" width="76" height="22" rx="3" fill="#0B0F17" fillOpacity="0.82" stroke="#22C55E" strokeWidth="1" />
          <text x="478" y="409" fill="#F1F5F9" fontSize="12" fontFamily="JetBrains Mono, monospace">
            CAR #14
          </text>

          {/* Motorcycle bracket */}
          <rect x="305" y="540" width="46" height="72" rx="4" fill="rgba(245,158,11,0.06)" stroke="#F59E0B" strokeWidth="2" />
          <rect x="305" y="514" width="78" height="22" rx="3" fill="#0B0F17" fillOpacity="0.82" stroke="#F59E0B" strokeWidth="1" />
          <text x="313" y="529" fill="#F1F5F9" fontSize="12" fontFamily="JetBrains Mono, monospace">
            MOTO #22
          </text>

          {/* Foreground sedan */}
          <rect x="700" y="645" width="135" height="160" rx="4" fill="rgba(56,189,248,0.06)" stroke="#38BDF8" strokeWidth="2" />
          <rect x="700" y="619" width="76" height="22" rx="3" fill="#0B0F17" fillOpacity="0.82" stroke="#38BDF8" strokeWidth="1" />
          <text x="708" y="634" fill="#F1F5F9" fontSize="12" fontFamily="JetBrains Mono, monospace">
            CAR #09
          </text>

          {/* Subtle virtual counting line */}
          <line x1="160" y1="595" x2="860" y2="595" stroke="#3B82F6" strokeWidth="1.5" strokeDasharray="8 6" opacity="0.65" />
        </svg>

        {/* Top bar: Brand + Demo overlay label */}
        <div className="relative z-10 flex items-center justify-between">
          <BrandLogo onDark />
          <span className="hidden rounded-md border border-white/15 bg-[#0B0F17]/70 px-2.5 py-1 text-[11px] font-medium text-[#A6B2C7] backdrop-blur-sm sm:inline-block">
            Demonstration visualization
          </span>
        </div>

        {/* Bottom headline + 3 capability indicators */}
        <div className="relative z-10 mt-6 max-w-xl lg:mt-0">
          <h1 className="text-2xl font-semibold leading-[1.08] tracking-tight text-white sm:text-4xl lg:text-[46px]">
            Intelligent Traffic
            <br />
            Analytics System
          </h1>
          <p className="mt-3 max-w-lg text-sm leading-relaxed text-[#CBD5E1] sm:mt-4 sm:text-[15px]">
            {BRANDING.tagline}
          </p>

          <div className="mt-5 flex flex-wrap gap-x-6 gap-y-2.5 border-t border-white/15 pt-4 text-xs font-medium text-[#E2E8F0] sm:mt-6 sm:pt-5">
            <div className="flex items-center gap-2">
              <Scan className="h-4 w-4 text-[#38BDF8]" />
              <span>Vehicle Detection &amp; Tracking</span>
            </div>
            <div className="flex items-center gap-2">
              <BarChart3 className="h-4 w-4 text-[#22C55E]" />
              <span>Traffic Flow Analytics</span>
            </div>
            <div className="flex items-center gap-2">
              <ShieldAlert className="h-4 w-4 text-[#F59E0B]" />
              <span>Violation Monitoring</span>
            </div>
          </div>
        </div>
      </section>

      {/* RIGHT SECTION — CLEAN AUTHENTICATION PANEL */}
      <section className="flex flex-col justify-between bg-[#0B0F17] px-6 py-8 sm:px-10 lg:px-12 lg:py-9">
        <div className="hidden justify-end lg:flex">
          <Link
            to="/about"
            className="text-xs font-medium text-[#A6B2C7] transition-colors hover:text-white"
          >
            About Project
          </Link>
        </div>

        <div className="mx-auto w-full max-w-[400px] py-4 lg:py-0">
          <div>
            <h2 className="text-[28px] font-semibold tracking-tight text-[#F1F5F9]">Welcome back</h2>
            <p className="mt-1.5 text-sm text-[#A6B2C7]">
              Sign in to access your traffic analytics workspace.
            </p>
          </div>

          <form onSubmit={handleSubmit(onSubmit)} className="mt-7 space-y-5" noValidate>
            {serverError && (
              <div
                role="alert"
                className="rounded-control border border-[#EF4444]/40 bg-[#EF4444]/10 px-3.5 py-2.5 text-xs font-medium text-[#FCA5A5]"
              >
                {serverError}
              </div>
            )}

            <div className="space-y-2">
              <Label htmlFor="username" className="text-[#CBD5E1]">
                Username
              </Label>
              <div className="relative">
                <User className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#8996AC]" />
                <Input
                  id="username"
                  type="text"
                  autoComplete="username"
                  placeholder="Enter your username"
                  className="h-12 border-[#293345] bg-[#151B28] pl-10 text-[#F1F5F9] placeholder:text-[#64748B]"
                  aria-invalid={Boolean(errors.username)}
                  {...register("username")}
                />
              </div>
              {errors.username && (
                <p className="text-xs text-[#FCA5A5]">{errors.username.message}</p>
              )}
            </div>

            <div className="space-y-2">
              <Label htmlFor="password" className="text-[#CBD5E1]">
                Password
              </Label>
              <div className="relative">
                <Lock className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#8996AC]" />
                <Input
                  id="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  placeholder="Enter your password"
                  className="h-12 border-[#293345] bg-[#151B28] pl-10 pr-11 text-[#F1F5F9] placeholder:text-[#64748B]"
                  aria-invalid={Boolean(errors.password)}
                  {...register("password")}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  className="absolute right-3 top-1/2 -translate-y-1/2 rounded-md p-1 text-[#8996AC] transition-colors hover:text-[#F1F5F9]"
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
              {errors.password && (
                <p className="text-xs text-[#FCA5A5]">{errors.password.message}</p>
              )}
            </div>

            <Button
              type="submit"
              size="lg"
              disabled={isSubmitting}
              className="h-12 w-full bg-[#3B82F6] text-white hover:bg-[#2563EB]"
            >
              {isSubmitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Signing in...
                </>
              ) : (
                <>
                  Sign In
                  <ArrowRight className="h-4 w-4" />
                </>
              )}
            </Button>
          </form>

          <div className="mt-5 rounded-control border border-[#293345] bg-[#151B28]/80 px-3.5 py-2.5 text-xs">
            <div className="flex items-center justify-between text-[#CBD5E1]">
              <span className="font-medium">Demo Administrator Access</span>
              <span className="text-[10px] uppercase tracking-wider text-[#38BDF8]">Project Demo</span>
            </div>
            <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 font-mono text-[12px] text-[#F1F5F9]">
              <span>
                <span className="text-[#A6B2C7]">User:</span> admin
              </span>
              <span>
                <span className="text-[#A6B2C7]">Pass:</span> admin123
              </span>
            </div>
          </div>

          <p className="mt-4 text-center text-xs text-[#A6B2C7]">
            Need access? Contact your system administrator at{" "}
            <a
              href={`mailto:${BRANDING.adminContactEmail}`}
              className="font-medium text-[#38BDF8] hover:underline"
            >
              {BRANDING.adminContactEmail}
            </a>
            .
          </p>
        </div>

        <div className="flex items-center justify-between border-t border-[#293345]/80 pt-4 text-xs text-[#A6B2C7]">
          <span>Authorized personnel only.</span>
          <Link to="/about" className="text-[#CBD5E1] hover:text-white lg:hidden">
            About Project
          </Link>
          <span className="hidden lg:inline">{BRANDING.compactName}</span>
        </div>
      </section>
    </div>
  );
}
