# Frontend design system

React 19, TypeScript and Vite. There is no component, chart, router or state library. The only runtime additions are `lucide-react` icons and three self-hosted fonts.

## Tokens

`src/styles/tokens.css` holds every color, space and motion value for both themes. Components use names such as `--surface`, `--muted`, `--brand` and `--warn`, never a raw color.

| Use | Dark | Light |
| --- | --- | --- |
| Page, surface | `#0b1220`, `#111e30` | `#f3f6f9`, `#ffffff` |
| Text, secondary text | `#f1f5f9`, `#9fb0c5` | `#0f1b2d`, `#506178` |
| Brand | `#14b8a6` | `#0c766c` |
| Good, warning, bad | `#34d399`, `#fbbf24`, `#fb7185` | `#0a7050`, `#8a5300`, `#b91c44` |

Chart colors are a separate set, checked for color-blind separation and contrast on each surface. English, Hindi, Hinglish and Tamil always keep the same color.

Text uses Geist, with Noto Sans Devanagari and Noto Sans Tamil for Hindi and Tamil. A browser downloads a script's font only when the page uses it.

## Components

| File | Contains |
| --- | --- |
| `ui/kit.tsx` | PageHeader, Card, StatusBadge, CaseBadge, EmptyState, ErrorState, LoadingSkeleton, Notice, Tooltip, Freshness, SearchBox, Segments, Tabs, Drawer, ConfirmationDialog, Toast, ErrorBoundary |
| `ui/charts.tsx` | ChartCard with a table view, DataTable, TrendChart, BarList, Funnel, ShareBar |
| `ui/case.tsx` | Timeline, Journey, chat Thread, PolicyChecks, Offer |
| `ui/scenes.tsx` | The small looping drawings on the evaluation guide |
| `pages/try.tsx` | The public AI agent chat. It reuses the demo lab's room without the operator controls. |
| `pages/shell.tsx` | Sidebar, top bar, command search, demo banner, workspace context |
| `lib/api.ts` | Session, typed requests, and a small cache that shares, cancels and refreshes reads |

## Rules

- State is always a word and an icon. Color only supports it.
- "Verified" appears only when the courier's record matches.
- Simulated things say so where they are shown.
- An unknown number reads "No data". It is never shown as zero.
- Times are in IST.
- Motion takes 160 to 240 ms and shows a change of state. It is off when the system asks for reduced motion. The evaluation guide is the one exception: its drawings loop, hold no data and can be paused.
- Dialogs and drawers use the native `<dialog>`, which keeps focus inside and closes with Escape.
- Nothing may be inlined as a `data:` address in CSS. The production content policy blocks it.

## Widths

The sidebar becomes a menu below 1,100 px. The conversation page has three panels above 1,100 px, two above 860 px and one below. Tables become cards on phones.
