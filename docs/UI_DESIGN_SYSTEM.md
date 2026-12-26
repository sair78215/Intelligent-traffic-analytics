# UI Design System — TrafficLens AI

**Official Project Title:** Intelligent Traffic Analytics System  
**Compact Brand Identity:** TrafficLens AI  
**Stack:** React 18 · TypeScript · Vite · Tailwind CSS · Radix UI · Lucide React · Apache ECharts · React Router · TanStack Query · React Hook Form · Zod

## 1. Semantic Color Tokens

### Dark Theme (Primary)
| Token | CSS Variable | Hex | Purpose |
| :--- | :--- | :--- | :--- |
| Application Background | `--bg-app` | `#0B0F17` | Main viewport canvas |
| Sidebar Background | `--bg-sidebar` | `#0F1420` | Persistent navigation rail |
| Card Surface | `--bg-card` | `#151B28` | Primary data containers |
| Elevated Surface | `--bg-elevated` | `#1B2231` | Dropdowns, tooltips, modals |
| Secondary Surface | `--bg-secondary` | `#202938` | Hover rows, inset KPI boxes |
| Subtle Border | `--border-subtle` | `#293345` | 1px hairlines & dividers |
| Primary Text | `--text-primary` | `#F1F5F9` | Headings, values, body |
| Secondary Text | `--text-secondary` | `#A6B2C7` | Labels, descriptions |
| Muted Text | `--text-muted` | `#8996AC` | Captions, metadata |
| Primary Blue | `--accent-blue` | `#3B82F6` | Primary CTAs, active nav |
| Primary Hover | `--accent-blue-hover` | `#2563EB` | Interactive hover |
| Success Green | `--status-success` | `#22C55E` | Completed, LOW congestion, normal |
| Warning Amber | `--status-warning` | `#F59E0B` | Warnings, MODERATE congestion |
| Critical Red | `--status-critical` | `#EF4444` | Critical alerts, HIGH congestion |
| Information Cyan | `--status-info` | `#38BDF8` | Running jobs, info notices |
| AI Accent Purple | `--accent-ai` | `#A78BFA` | Admin badge, night mode tag |

### Light Theme
High-contrast light palette (`#F5F7FA` app background, `#FFFFFF` sidebar/cards, `#E2E8F0` borders, `#0F172A` primary text, `#2563EB` primary blue). Supports **Dark**, **Light**, and **System** modes persisted locally in `localStorage`.

### Standard Vehicle Category Colors
Used consistently across ECharts doughnuts, bars, legends, and OpenCV overlays:
- **Car:** `#22C55E` (Emerald green)
- **Motorcycle:** `#F59E0B` (Amber)
- **Bicycle:** `#06B6D4` (Cyan)
- **Bus:** `#A78BFA` (Purple)
- **Truck:** `#60A5FA` (Slate/sky blue)

## 2. Typography
- **Primary UI Font:** `Inter` (`tabular-nums` on all numeric metrics & table counts)
- **Technical Monospace:** `JetBrains Mono` (track IDs, plates, job IDs, timestamps, speed/config values)
- **Scale:** Login title `46px`, Page heading `26px`, Primary KPI `28px`, Card title `14px`, Body `14px`, Table `13px`, Supporting `11–12px`.

## 3. Spacing, Radius & Motion
- 8px spacing scale; desktop page padding `24–32px`, card padding `20px`, card radius `12px`, control radius `8px`, input height `44–48px`.
- Transitions: buttons `150ms`, sidebar collapse `200ms`, progress bar `300ms`.
- Full `@media (prefers-reduced-motion: reduce)` respect.
- Accessible visible focus rings (`2px solid var(--accent-blue)`), keyboard navigation, semantic HTML, ARIA labels, and non-color-only status badges.
