# UI/UX Design Brief

## Audience and tone

Gym owners and trainers in India, many on mid-range Android phones, and members from teenagers to people in their sixties. Language is plain, short and kind: "Walk fast for 20 minutes", not "Zone 2 cardio". No jargon without a one-line explanation.

## Brand hierarchy

1. The **gym** is the first thing people see: logo and name on sign-in, the menu, the mobile top bar and invoices.
2. **Veltrix** is always present but quiet: icon in the browser tab, mark and name at the bottom-right of the sign-in banner, and "Veltrix, © 2026 Veltrix" under the profile card (desktop) or at the page foot (mobile). The credit's size and wording are fixed.
3. Customisation never wins over the product. Gyms choose logo and name. Only the Veltrix team sets the colour scheme. Everyone else picks light or dark.

## Screens by audience

- **Owner**: a dashboard that answers "how is my gym doing?" in one look; clear money and renewals; activities shown next to memberships.
- **Trainer**: today's clients, check-ins to answer, no money anywhere.
- **Member (standard)**: today's workout and meal, streak, progress, messages.
- **Member (simple, 40+)**: Home, My plan, Account. One big "today" card. Large text and buttons. Plans as sentences. Pay and download the bill without hunting.
- **Veltrix team**: dense, scannable tables; health at a glance; every gym one click away.

## Responsive behaviour

Phone: top bar with the gym logo and name, bottom dock (More for extra items), credit at the foot. Tablet: same as phone until wide enough for the sidebar. Desktop: sidebar with gym brand, navigation, profile card, Veltrix credit.

## Required states

Loading skeletons, empty states with the next step, friendly errors with Try again, offline and slow-network banner, no search results, permission denied, session expired, form validation beside fields, success toasts.

## Content rules

Money as ₹ with Indian digit grouping. Dates like "12 Mar 2026". Buttons say what they do ("Record payment", "Erase for good"). Destructive actions ask once and say what stays.

## Acceptance checks

- Gym logo and name appear on sign-in, desktop menu, mobile top bar and invoice PDF.
- Veltrix credit is visible on every signed-in screen on every device, and cannot be hidden by gym branding.
- A 60-year-old can find today's workout and pay a bill without help.
- Every list has loading, empty and error states.
