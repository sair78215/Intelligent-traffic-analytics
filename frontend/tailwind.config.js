/** @type {import('tailwindcss').Config} */
export default {
  darkMode: ["class"],
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "-apple-system", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
      },
      colors: {
        background: "var(--bg-app)",
        sidebar: "var(--bg-sidebar)",
        surface: "var(--bg-card)",
        elevated: "var(--bg-elevated)",
        secondary: "var(--bg-secondary)",
        border: "var(--border-subtle)",
        foreground: "var(--text-primary)",
        "fg-secondary": "var(--text-secondary)",
        "fg-muted": "var(--text-muted)",
        primary: {
          DEFAULT: "var(--accent-blue)",
          hover: "var(--accent-blue-hover)",
        },
        success: "var(--status-success)",
        warning: "var(--status-warning)",
        critical: "var(--status-critical)",
        info: "var(--status-info)",
        ai: "var(--accent-ai)",
      },
      borderRadius: {
        card: "12px",
        control: "8px",
      },
      boxShadow: {
        subtle: "0 1px 2px rgba(0, 0, 0, 0.25)",
        elevated: "0 8px 24px rgba(0, 0, 0, 0.28)",
      },
    },
  },
  plugins: [],
};
