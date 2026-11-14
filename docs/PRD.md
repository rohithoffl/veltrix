# Product Requirements: Veltrix

## 1. Problem

Indian gyms run on notebooks, WhatsApp groups and spreadsheets: renewals are missed, trainers see money they should not, members get generic plans, and owners cannot tell who actually trains. The people who run these gyms are not technical, and many members are over 40 and not comfortable with fitness apps.

## 2. Product

Veltrix is a gym management app sold to gyms as a service. Each gym gets its own branded space; the Veltrix team runs the platform.

## 3. Users

- **Owner**: runs the gym and its money. Wants one screen that says how the business is doing.
- **Trainer**: coaches members. Must never see money.
- **Member**: wants to know what to do today, and to pay and get a bill.
- **Veltrix team**: onboards gyms, runs trials, collects subscriptions, watches health and usage.

## 4. Requirements

| # | Requirement | Status |
|---|---|---|
| 1 | Owner dashboard covers extra activities (Zumba, swimming, kickboxing, MMA, ...) with revenue and member counts per activity | Done |
| 2 | Personal training is an add-on to a membership (for example 12,000 a year plus 6,000 a month, or 18,000 for three months) with sessions tracked | Done |
| 3 | Workout and diet plans are assigned for 30 days and refreshed every 30 days | Done |
| 4 | Members 40+ get a much simpler dashboard and plain-language plans; everyone gets non-technical wording | Done |
| 5 | Veltrix team can switch features on or off per gym (store, swimming, zumba, ...) and organise gyms by Trial, Subscribed, Suspended, Closed | Done |
| 6 | Trial section with dates; a gym moves to the paid list when the team confirms | Done |
| 8 | Store works as member requests (no online charge) that staff close after handing over and taking payment | Done |
| 9 | Owner adds a UPI ID or scanner image so members can pay for memberships and store requests by scanning (confirmed manually at the desk) | Done |
| 10 | Veltrix team switches store, supplements, cafe, marketplace and promotions on or off per gym | Done |
| 11 | Owners can delete packages (until sold), offers, store items, rewards and challenges; the Veltrix team can delete a closed gym after typing its code | Done |
| 7 | Client tracker: payments, usage, speed, errors, downtime, logs | Done |
| 8 | Branding: Veltrix icon in the browser tab; gym logo and name on sign-in, menus and invoices; Veltrix credit always visible; same on phone and tablet | Done |
| 9 | Owner sets GST per package; prices are GST-inclusive | Done |
| 10 | Per-gym invoices with logo and membership details; sent to the member by WhatsApp link and visible in the app | Done |
| 11 | Veltrix team can edit every setting of a gym | Done |
| 12 | Platform overview: gyms paid, on trial, actually using; grant trials and service | Done |
| 13 | Facilities in packages (steam, sauna...): per-package visit allowance (count per package, month, week or day, or unlimited, with an optional use-within window), desk records visits with undo, member sees what is left. Switched on per gym by the Veltrix team | Done |
| 13 | Veltrix invoices: make an invoice for a gym's trial, subscription and setup fee, with line items, optional GST, PDF and a WhatsApp send link; mark paid or cancel | Done |
| 13 | Leads: note down people who enquire (phone stored encrypted, duplicates flagged), follow-up list with call and WhatsApp buttons, stages and lost reasons, joins automatically when added as a member, owner's numbers by source, and a public enquiry form with a link or QR per channel. Switched on per gym by the Veltrix team | Done |
| 13 | Fast on cheap phones and slow networks | Done within free-tier limits |
| 14 | Security and legal baseline (see Security.md and docs/legal) | Done; legal templates need a lawyer |

## 5. Out of scope for now

Paid WhatsApp API (on hold), SMS one-time codes, native mobile apps, multi-branch chains, accounting integrations, live payments (test mode until the advance payment).

## 6. Success measures

- Gyms using the app weekly versus gyms paying.
- Renewals made on time.
- Share of members who open the app at least weekly.
- Support requests per gym per month.
- Error rate under 1% and median response under 500 ms.

## 7. Risks

- GST treatment of gym services: the owner must confirm the rate with a Chartered Accountant.
- Data protection law (India DPDP Act, GDPR for any EU users): legal documents are templates and need lawyer review.
- Free-tier limits (sleep, storage, database region) before the first paying client.
