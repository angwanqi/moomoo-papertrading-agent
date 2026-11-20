# Frontend Style System

## Approach

The repository contains a single static read-only dashboard under `web/`, built with vanilla HTML + CSS + JavaScript. There is no component framework, no build step, no SCSS/PostCSS pipeline, and no external UI library.

Styling follows a **CSS custom properties (variables) token system** centered on a `:root` design-token block in `web/dashboard.css`. Two complementary naming layers are used:
- `--desk-*` tokens (`--desk-bg`, `--desk-fg`, `--desk-surface`, `--desk-muted`, `--desk-border`, `--desk-accent`) define the internal "Desk" palette.
- `--site-*` tokens (`--site-bg`, `--site-fg`, `--site-accent`, `--site-surface`, `--site-muted`, `--site-border`, `--site-font`, `--site-radius`, `--site-space`, `--site-type`, `--site-motion`) expose those values to layout rules, allowing the same stylesheet to be reused across contexts.

Typography and spacing use scale multipliers rather than fixed pixel values:
- Font size = `calc(<base> * var(--site-type, 1))`
- Spacing = `calc(<base px> * var(--site-space, 1))`
- Motion duration = `calc(160ms * var(--site-motion, 1))`
This gives a single knob for zoom/accessibility scaling through `--site-type`.

## Theming

Three theme entry points coexist in `dashboard.css`:
1. Default light theme via `:root` with `color-scheme: light`.
2. Automatic dark mode via `@media (prefers-color-scheme: dark)` targeting `:root:not([data-theme="light"])`.
3. Forced dark mode via `:root[data-theme="dark"]`.

`appearance.js` toggles the `data-theme` attribute and switches the Sun/Moon SVG visibility using paired `--light-asset` / `--dark-asset` variables so the same DOM node renders different assets per theme.

The comment at the top of the file explicitly anchors the accent to Qoder's brand palette:
> "Qoder website tokens: primary-btn #255a41, primary-growth #80c776 (qoder.com)."
Light uses `#255a41`; dark swaps to `#80c776`. Derived tones (`--tint`, `--hover`, `--accent-ink`, `--chart-accent`) are computed with `color-mix(in srgb, …)` rather than hand-picked hex values.

Semantic color tokens cover three states beyond neutral UI:
- `--positive` / `.positive` — gains, green outcomes.
- `--negative` / `.negative` — losses, red outcomes.
- `--warning` / `.notice` — warnings and advisory banners.
These are remapped per theme (e.g., positive shifts from `#28734c` → `#8bcea0`).

## Layout & Component Conventions

- Global reset: `* { box-sizing: border-box }`, `[hidden] { display: none !important }`, `html { scrollbar-gutter: stable }`.
- Base typography: body uses `-apple-system, BlinkMacFont, "Segoe UI", sans-serif` with antialiased font-smoothing.
- Focus accessibility: `:focus-visible` gets a 3px outline using `--accent-ink`.
- App shell: a two-column CSS Grid (`264px minmax(0, 1fr)`) creates a sticky sidebar + main area.
- Cards and metrics share a base `.card` / `.metric` style (surface, border, radius, shadow) with semantic modifiers (`.metric-equity`, `.metric-positive`, etc.).
- Badge system: `.badge.neutral|info|positive|negative|warning` variants reuse the same shape and padding.
- Buttons: `.button.primary` overrides surface/border with `--site-accent` and `--site-on-accent`.
- Charts: `.chart-container` holds inline SVGs; chart colors derive from `--chart-accent`.

Responsive behavior is fluid and percentage-based:
- Headings use `clamp()`.
- Main content width caps at `1900px` with `clamp(24px, 2.6vw, 48px)` horizontal padding.
- The metrics grid uses `minmax(0, 1.65fr) repeat(3, minmax(0, 1fr))` to collapse gracefully.
- Tables live inside `.table-scroll` wrappers with an accessible `tabindex=0` region.

## Accessibility

The HTML (`web/index.html`) is structured as an ARIA tablist/tabpanel set:
- Navigation tabs carry `role="tab"`, `aria-selected`, `aria-controls`, and `tabindex`.
- Panels use `role="tabpanel"` and `aria-labelledby`.
- Screen-reader-only text uses `.sr-only`.
- A skip link jumps directly to `#main`.
- Live announcements go to an `aria-live="polite"` announcer element.
- Images include `alt` text; decorative icons use `aria-hidden="true"`.

## Files

| File | Role |
|---|---|
| `web/index.html` | Single-page shell; defines the tabbed panels (overview, orders, agents, decisions, runs, schedules), ARIA structure, and asset references. |
| `web/dashboard.css` | Complete stylesheet: design tokens, theme definitions, layout, components, badges, cards, charts, notices. |
| `web/appearance.js` | Theme toggle (`data-theme` switch) and Sun/Moon asset visibility. |
| `web/dashboard.js` | UI logic that reads JSON snapshots and populates the DOM; styling is purely presentational. |
| `web/assets/*` | Inline Qoder logo, wordmark, duck mascot, and other static images referenced by the page. |

There is no separate design-tokens file, no utility class library, and no CSS-in-JS or preprocessor layer — all tokens and components live in `dashboard.css`.