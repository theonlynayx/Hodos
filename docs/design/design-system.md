# Hodos design system

The v0.12.1 foundation applies to the shared shell and selected controls. It retains React, TypeScript, Tauri, the existing vector icon set and native form controls. The approved mockups guide density, hierarchy and palette. Workspace-specific layout work follows in subsequent milestones.

## Launch the native showcase

From `apps/desktop`, run `pnpm tauri dev` with the configured local Hodos engine. In the running Windows app, choose **Settings** and **Design system**. The development URL also accepts `?design-system`. Use **Open Hodos** to return to the app. Theme and language use the standard local preferences. The showcase labels its synthetic examples, accesses no project data and is excluded from production frontend bundles.

## Tokens and themes

`apps/desktop/src/tokens.css` defines the shared palette. Apply semantic aliases when styling components. `foundation.css` owns shared component geometry. Workspace styles own placement, intrinsic media dimensions and domain-specific overlays.

| Role | Dark theme | Use |
| --- | --- | --- |
| `--canvas`, `--shell` | `#071B26`, `#09232F` | Window and fixed application rail |
| `--surface`, `--raised`, `--panel-inset` | `#0D2936`, `#143443`, `#0A222E` | Panels, floating controls and wells |
| `--line`, `--control-line` | `#244653`, `#607F8D` | Dividers and identifiable input boundaries |
| `--text`, `--muted` | `#EAF4F7`, `#9DB6C3` | Primary labels and metadata |
| `--accent`, `--accent-ink`, `--soft`, `--focus` | Teal, contrasting ink, selected surface and focus teal | Primary actions, selection and keyboard focus |
| `--success`, `--warning`, `--error`, `--info` | Green, amber, rose and blue | Operational status alongside visible text |
| `--simulation`, `--experimental`, `--unavailable` | Violet, amber and secondary text | Scientific provenance and availability |

Use the light equivalents through `light-dark()`. The system preference follows the operating-system color scheme. Segoe UI with Malgun Gothic fallback supports the compact English, French and Korean layouts without network font requests. Body text uses 14 px, metadata 12 px, headings 24 px, toolbar icons 16 px and normal controls 30 px. Spacing follows 4, 8, 12 and 16 px steps. Use 6 px control and 8 px panel radii. Reserve shadow for floating disclosures and dialogs. Use the SVG mark wherever scalable application identity is required.

## Component inventory

| Area | Components and usage |
| --- | --- |
| Actions | `Action` supports primary, secondary, ghost, destructive and loading variants. `IconAction` takes a visible-on-hover title and an accessible name. `ActionMenu` uses a native disclosure containing regular buttons. Compose a direct action and a disclosure when both operations are useful. |
| Inputs | Use `Field` for a native text, search, numeric, range, file or select control. Use native radio and checkbox groups inside a fieldset, `Toggle` for independent on/off preferences, and `ViewTabs` for segmented navigation between panels. |
| Navigation | `Breadcrumbs`, `Toolbar`, fixed rail and top bar, `ViewTabs`, standalone links and native disclosures. Tabs use roving focus and arrow keys. |
| Feedback | `Badge`, `Banner`, `TooltipAction`, `ConfirmAction`, `WorkspaceEmpty`, `WorkspaceNotice` and a local live-status banner. Delay destructive calls until confirmation. Use a visible state label when color changes. |
| Evidence | `Metric` and `EvidenceBadge` render observations, uncertainty, partial evidence, unavailable, unsupported, not applicable and simulated placement. A measured zero is a real number. A missing value is `null`. Keep model status, data quality and geographic provenance independent of the numeric value. |
| Layout | `Panel`, `.ui-grid`, `Toolbar` and `SplitPane`. Use `min-width: 0` for shrinkable children, and `.ui-file-name` with an accessible full name and a `title` for clipped labels. The split panes scroll independently and retain sticky controls. At 740 px and below, the inspector stacks and the divider is removed from keyboard navigation. |
| Charts | `Chart`, `Trend` (line, area and sparkline), `Bars` (both orientations), `DonutPlot`, `Contributions`, `CoverageTimeline`, `ScenarioInterval` and `ChartLegend`. The existing Analytics composition chart uses `DonutPlot` with its original labels and percentages. |

Chart inputs are already calculated and ordered by their caller. Supply an explicit `null` for a missing observation interval so line and area charts end and resume on either side. Keep measured zero visible and express unobserved coverage separately. Provide localized labels, units, a heading, and suitable adjacent legend or tabular data. Use interval bars for bounds and use contributions on a declared scale. Preserve model and observation provenance outside the chart. The shared series charts do not infer missing observations or normalize scientific contributions.

## Accessibility and evidence

The SVG mark is decorative where the wordmark supplies the name. Controls retain native focus and labels. Escape closes the action disclosure and the modal; the disclosure returns focus to its trigger. The split divider supports pointer drag, arrow keys and Home/End and exposes its limits through the separator role. The stylesheet preserves focus rings, offers a forced-color fallback and respects reduced motion for the busy indicator. The native harness checks English, French and Korean in dark and light themes and records emulated Windows WebView2 viewport sizes. These captures cover layout at the specified sizes. Physical display scaling and assistive-technology sessions remain open.

Calculated light and dark contrast ratios, respectively, were 13.76:1 and 13.54:1 for body text on panels, 6.32:1 and 7.14:1 for secondary text, 6.58:1 and 9.75:1 for primary button text, and 3.26:1 and 3.84:1 for the control boundary against the input well. These checks cover representative token pairs.

The visual review and artifact paths are in the [traceability register](../development/v012-visual-traceability.md). Native verification is reproducible with `scripts/verify-design-system-native.mjs`. Provide a development executable, a running Vite server on loopback port 1420 and a disposable copy of the restored simulation manifest. Raw logs and screenshots live under `artifacts/design-system-v0.12.1/`.
