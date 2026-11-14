# Design System

The source of truth is `frontend/src/styles/app.css` (CSS variables) and `frontend/src/components/ui.jsx`. This document explains the rules; read the files for exact values.

## Principles

1. **Plain and calm.** Short words, one main action per screen, generous spacing.
2. **Veltrix stays visible.** A gym's name and logo lead the screen, but the Veltrix mark in the tab, the sign-in banner corner and the "© 2026 Veltrix" credit are fixed in size and wording and are never replaced by gym branding.
3. **Customisation has limits.** Gyms upload a logo and name. Only the Veltrix team can choose a colour scheme. Everyone else switches light or dark.
4. **Same on every device.** Sidebar on desktop, top bar and bottom dock on phones and tablets. The credit sits under the profile card on desktop and at the foot of the page on mobile.
5. **Readable first.** Buttons and inputs are about 42 to 46 px tall (56 px in simple mode). Simple mode raises body text to 19 px. Check contrast in both light and dark when adding colours.

## Foundations

- **Colour**: semantic variables (`--bg`, `--text`, `--a` accent, `--good`, `--warn`, `--bad` and their washes). Components use variables only.
- **Type**: Instrument Sans and Doto, self-hosted from the app bundle (`@fontsource`), so there are no requests to Google Fonts (privacy and speed). Numbers use tabular figures.
- **Spacing and radius**: a small scale used through `--r-md` and the stack and row helper classes.
- **Icons**: `components/Icon.jsx`, one stroke style.

## Components (in `ui.jsx` and `components/`)

Modal, Tabs, Segmented, Skeleton, PageSkeleton, Empty, ErrorNote, PageHead, Meter, toasts, Avatar, GymLogo and GymBrand (gym identity), Logo and LogoMark (Veltrix), ThemePicker (Veltrix team only), LogoUploader, ConnectionBanner.

## States every screen handles

Loading (skeleton, not a spinner), empty (says what to do next), error (plain sentence and Try again), offline and slow network (banner), no search results, permission denied (friendly 403 message), session expired (back to sign-in with a note), form validation (next to the field), success (toast).

## Simple mode (members 40+ or by choice)

Three tabs only (Home, My plan, Account). Larger text and buttons, one clear "today" card, plans written as sentences ("Walk fast for 20 minutes. Rest 2 minutes."), no charts, no jargon (no "reps", "RPE", "macros" without a plain explanation).

## Accessibility

Labelled inputs, visible focus, keyboard-friendly dialogs, `aria-live` status messages, no information by colour alone, respects reduced motion.

## Hardware polish layer and client colours

A visual-only layer added on top of the existing system (no logic, API or data changes).

**Client colours.** A gym's look is its colour scheme: one of eight presets or `Custom` (a main and a highlight colour),
chosen by the Veltrix team in the platform console (Gyms, open a gym, Colour scheme). `ThemeProvider` turns it into
`--a`, `--b`, `--c` and the matching ink colours. Everything new reads from those, so a client's colours flow through
automatically: KPI glows for healthy numbers, the sliding tab pill, the lit ticks on the scrubber, the focus ring and the
accent on the stone sheet.

**Tokens that do not follow the scheme** (they carry meaning). All at the top of `src/styles/app.css`:

| Token | Used for |
|---|---|
| `--glow-warn` | amber/coral glow on a number that needs action soon (ending this week, streaks at risk) |
| `--glow-bad` | muted terracotta glow on a negative change (revenue down on the same days last month) |
| `--glow-neutral` | cool slate glow when nothing is happening (nobody inside) |
| `--stone`, `--stone-ink` | the warm paper and ink of the action sheet |
| `--edge`, `--edge-hi`, `--edge-lo`, `--sheen` | the hairline top-lit card border and sheen (dark and light values) |
| `--xhair-band` | the band behind the hovered chart column |

**Pieces**
- KPI tiles take `data-tone="healthy | warn | bad | neutral | live"`; the glow follows the state of the number.
- `Tabs` and `Segmented` share one gliding pill (`useSlider` in `ui.jsx`). Roles, aria attributes and handlers are unchanged.
- `Modal` takes an optional `tone="stone"`: a side drawer on desktop and a bottom sheet on phones, with chunky ink pills.
  Used for Record a payment. Add `tone="stone"` to any other modal that is a quick, high-frequency action.
- `TickScrubber` replaces a plain range slider (days per week, check-in radius, weekly workouts done). It is a controlled
  input: the value is a string, `onChange` receives the new value as a string, and it is keyboard and touch operable.
- `Crosshair` and `LIFT` (in `ChartBits.jsx`) give the dashboard charts a crosshair and a lifted active bar.
- Members table: every row has a chevron; Ending soon and Expired rows add Remind (the same message and WhatsApp link as
  the Renewal reminders tab) and, for the owner, Renew (opens the existing Record a payment sheet for that member).
