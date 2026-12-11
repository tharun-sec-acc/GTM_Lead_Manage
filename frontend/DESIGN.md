# InsightPilots Design System & UI Transformation — Progress Tracker

## The Explorer

Atlantic Blue and Copper supersede Mulberry and Parchment. Daylight uses
Atlantic for primary actions and sea glass for selection. After Hours uses
layered ocean surfaces and sandstone actions. Copper draws attention to the
briefing, report cover, and selected data series. The existing InsightPilots
mark is used across both experiences.

Manrope handles everyday controls and records. Fraunces appears on the
briefing, public welcome experiences, and research cover. Both font files are
local WOFF2 Latin subsets with system fallbacks and their SIL Open Font
License notices in `app/fonts`. The assets total about 61 KB before transfer
compression. The orbital illustration is an original inline SVG.
[Fraunces source](https://github.com/undercasetype/Fraunces)
[Manrope source](https://github.com/google/fonts/blob/main/ofl/manrope/METADATA.pb)

Daily Briefing uses the existing calendar, research history, and approval
endpoints. The approvals section appears for authorized workspace roles and
links directly to the existing review view. The Observatory groups the key
metrics in one ruled strip and gives the pipeline chart labeled grid tracks.
Studio uses the existing node editor and simulation with a dotted work
surface and type-specific edge accents.

Before and after browser captures are stored under
`test-results/explorer-before-*.png` and `test-results/explorer-after-*.png`.
Open `test-results/explorer-gallery.html` for side-by-side review. The captures
use test fixtures to make the presentation reproducible. The directly linked
Intelligence Journal returned a backend 404 in the baseline. The scoped
fallback rewrite now lets the application page resolve first.
[Next.js rewrite order](https://nextjs.org/docs/app/api-reference/config/next-config-js/rewrites)

The production build reports 103 KB of shared first-load JavaScript, the
same as the baseline. The Dashboard reports 143 KB versus 142 KB before the
redesign. These are build sizes. Live performance and integration behavior
require separate measurement with a configured tenant.

The final Chromium visual sweep captured twelve routes in each theme and
the briefing at 390, 768, and 1024 px. The tested fixtures produced no
uncaught browser errors. The axe-core scan found zero automated WCAG
A/AA findings across the 24 desktop fixture states after fixes to legacy
contrast and accessible names. This scan covers the captured states.
Interactive states, live providers, and comprehensive assistive-technology
testing remain open.

The production build and all 23 Playwright tests passed. The route smoke
test now waits for the authenticated workspace shell and limits JSON mocks
to API requests, so a navigation returning a JSON fixture cannot count as
a successful page render.

The older section below records the previous direction and historical work.

Master tracker for the product-experience redesign. Update the status column
as each phase/module lands. Do not mark a module "done" without Playwright
verification + screenshots reviewed.

## Mulberry & Parchment refinement

Chromium comparisons used the same Dashboard and populated Analytics views for
all three directions. Mulberry gave selected states and primary actions a
distinctive identity while keeping the surrounding workspace warm. Burnt Sienna
& Stone read more rustic, led by `#944A35` on `#F1EEE9`. Deep Teal & Sand
felt cooler, led by `#24615A` on `#F3EFE5`. Both remain exploration palettes.
Local captures are in `test-results/palette-*.png`.

Midnight pairs near-black `#121012` with rose mulberry `#E394AB`. Both themes
share the editorial headings, utility typography, contextual navigation, and
workspace-specific layouts. Warm tan supports chart differentiation and subtle
tints. Status marks use the requested palette and status text uses separate
contrast-safe foregrounds.

This pass covers shared navigation, search, account screens, Dashboard, CRM,
Lead 360, Analytics, Automation, Shared Inbox, and Studio. The browser review
used a fixture identity and fixture analytics records. The full module audit
and live integration workflow verification remain tracked below.

## Status legend
`pending` → `in-progress` → `implemented` → `verified` | `blocked`

## Phase status

| Phase | Scope | Status | Notes |
|---|---|---|---|
| A — Audit | Route/component inventory, before-screenshots, baseline metrics | pending | |
| B — Directions | 3 visual concepts on representative screens, select one | pending | Landing already dark/monochrome (Nothing-inspired); app shell still light slate/indigo |
| C — Foundations | Tokens, typography, themes (light/dark/system), density, shared components | in-progress | theme.css Mulberry&Parchment + AA contrast pass + --ip-on-primary token DONE; global style.css tokenized (511 var refs); font stack pending |
| D — Shell | Layered nav, workspace switcher, command palette, breadcrumbs | in-progress | Nav groups existed; shell + ALL of style.css tokenized (dark-mode ready); collapse/favorites pending |
| E — Core | Dashboard, Intelligence, Prospecting, Lead 360, CRM, Inbox | in-progress | Dashboard overview restyled to Mulberry & Parchment (warm tints, tokenized surfaces); role-aware attention queue + remaining 5 modules pending |
| F — Specialized | Telephony, Marketing, Ads, Calendar, Commerce, Projects, Support, Portals, Analytics | pending | |
| G — Creative | Workflow canvas, Bot studio, Email studio, WhatsApp studio, AI UX | pending | |
| H — Admin & Onboarding | Settings consolidation, integrations, team, billing, guided onboarding | pending | |
| I — Verification | Full Playwright pass, visual regression, a11y, responsive, perf | pending | 19 e2e tests exist; extend for redesign |

## Module tracker

| Module | Route(s) | Status | Owner notes |
|---|---|---|---|
| Landing | `/` | verified | Dark monochrome done; hero aurora + press states added |
| Demo tour | `/demo` | verified | 6-step guided workflow, public |
| Auth | `/login` `/register` etc. | pending | |
| Dashboard | `/dashboard` | pending | Needs role-aware command centre |
| Insight Pilot | `/pilot` | pending | Functional fixes done (auth, recent leads, urgency) |
| Intelligence | `/intelligence` | pending | |
| Prospecting | `/prospecting` | pending | |
| Lead 360 | lead detail | pending | |
| CRM / Pipelines | `/crm` `/pipeline` | pending | |
| Unified inbox | `/inbox` | pending | |
| Telephony | `/calling` `/calls` | pending | Keep honest PSTN/demo states |
| Outreach/Sequences | `/outreach` `/followups` | pending | |
| Marketing/Ads | `/marketing` `/advertising` | pending | |
| Forms/Calendar | `/forms` `/calendar` | pending | |
| Commerce/CPQ/Deal rooms | `/commerce` `/deal-rooms` | pending | Invoice sign/share done |
| Customers/Support/Portals | `/customers` `/support` `/portal` | pending | |
| Projects | `/projects` | pending | |
| Automation/Studios | `/automation` `/studio` `/bots` | pending | |
| Analytics | `/analytics` | pending | |
| Settings/Admin | `/settings/*` | pending | Leads Excel export added |
| Public pages | `/invoice/[token]` `/p/*` `/book/*` `/call/*` `/client-portal/*` | pending | Token flows verified working |

## Design decisions log

- **Landing**: dark monochrome (Nothing-inspired) — black `#000`, ink `#f5f5f7`,
  hairlines `#1c1c1e`, pill buttons, dot-grid hero, aurora glow. Scoped via
  `--ip-*` token overrides in `app/home.module.css`.
- **App direction — DECIDED (user, this session)**: **Editorial Intelligence
  (light)** as the Signature Light base — porcelain surfaces, deep ink type,
  muted emerald/pine accent, editorial hierarchy, minimal borders, generous
  purposeful spacing. Midnight Dark + System themes still required (§7).
- **Density — DECIDED**: comfortable default + compact toggle, persisted per
  user (localStorage → later server pref if profile supports it).
- **Palette — DECIDED (user, supersedes Mulberry & Parchment)**: **The
  Explorer — Atlantic Blue & Copper**. Daylight: canvas `#F0F2EF`, surface
  `#FCFDFB`, ink `#192E33`, muted `#5C7378`, Atlantic `#183C49` actions,
  copper `#AD7254` signature accent (`--ip-accent`), borders `#D7E2E0`.
  After Hours: ocean `#132D35`/`#193943`/`#21444E`, copper `#D0A187`
  interactive. Tokens live in `app/theme.css`; brand line "See further.
  Move smarter." / "Business, in motion." Typography: Fraunces (editorial,
  via @font-face) + Manrope/sans (operational). Fraunces woff2 already in
  `app/fonts/`.
- **Appearance prefs location**: theme + density controls moved from topbar
  into `/settings/profile` (Appearance card); labels Daylight / After Hours /
  System + Cozy / Compact.
- **Backup palettes explored**: Burnt Sienna & Stone, Deep Teal & Sand —
  documented here; Mulberry prioritized per user direction.
- **Design references (principles, not copies)**: Linear precision, Stripe
  hierarchy, Raycast command UX, Notion workspace flexibility.
- **Themes required**: Signature Light (default), Midnight Dark, System.
  Persisted, no-flash, density toggle (comfortable/compact).

## Verification checklist (per module before `verified`)

- [ ] Playwright screenshot reviewed (light + dark)
- [ ] Loading / empty / error / success states checked
- [ ] Keyboard nav + focus visible
- [ ] Mobile viewport (390px) checked
- [ ] No console errors / hydration warnings
- [ ] Backend functionality preserved (API calls unchanged)
- [ ] `tsc --noEmit` clean; `next build` clean for touched routes

## Phase A — Audit findings (recorded)

**Inventory**: 57 page routes, 32 shared components, App Router + CSS
modules + `style.css`/`brand-theme.css` global tokens.

**Route groups for nav redesign**:
- Home: `/dashboard` `/overview` `/pilot` `/demo`
- Discover: `/intelligence` `/market-intelligence` `/signals` `/prospecting` `/products/[slug]/*` (product workspaces)
- Sales: `/crm` `/leads/[id]` `/deal-rooms` `/meetings`
- Marketing: `/advertising` `/followups` `/omnichannel`
- Automation: `/automation` `/studio` `/telephony`
- Operations: `/commerce` `/customers` `/projects` `/renewals` `/portals`
- Insights: `/analytics` `/admin/quality`
- Settings: `/settings/*` (9 sub-pages) · Public: `/` `/demo` `/login` etc.

**Baseline metrics (verified this session)**:
- `tsc --noEmit` clean · `next build` 46+ routes clean
- Playwright e2e 19/19 · Backend 518/518 pytest
- Known UI debt: flat ~57-item surface, light slate/indigo theme only,
  no dark theme in app, no density modes, command palette exists,
  honest-status labels already correct in places (PSTN demo, templates)

**Phase A status: inventory + baselines DONE; before-screenshots PENDING**
(capture during Phase B prototype comparison — dev server on :3105)

## Known constraints

- Backend contracts frozen unless justified + tested.
- Honest status labels required (PSTN demo, WhatsApp template approval,
  typed-name signature ≠ certified e-sign, OCR needs_review).
- No fake metrics/progress. Charts use real API data only.
