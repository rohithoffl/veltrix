# App Flow

## Sign-in

- **Gym link** `/g/<code>`: the sign-in page shows the gym's logo and name where "Veltrix" would be, with the Veltrix mark and name at the bottom-right of the banner. The link installs as that gym's app.
- **Member**: gym code, mobile number, PIN. **Owner or trainer**: gym code, email, password. **Veltrix team**: `/platform/login`, with a 6-digit code if two-step sign-in is on.
- A session that ends on its own returns to sign-in with "You were signed out."

## Joining

1. Member opens the gym's join link, enters first name, phone, a PIN, and agrees to data storage (and, separately, optional WhatsApp messages).
2. Onboarding questions (goal, experience, days, food preference, age). Plans are made from these.
3. The member sees their home. Age 40 and over (or "simple" chosen in Account) gets three tabs only.

## Front desk adds a member

Owner or trainer adds the member with photo and profile, picks a package, records the payment (cash, UPI, card, bank). The invoice is created at once (gym logo, membership details, GST per package). A "Send invoice on WhatsApp" button opens WhatsApp with the invoice link ready to send. The member also sees the invoice in the app.

## Packages, add-ons and renewals

Membership first. PT and activities (Zumba, swimming, MMA, ...) are add-ons that need an active membership. Each has its own price, GST rate, length and, for PT, session count. Renewals are listed with reminders; the owner sees the activity mix on the dashboard.

## Facilities (steam, sauna)

Only for gyms where the Veltrix team switched the module on. The owner adds facilities under Settings, Facilities, then opens a package and ticks what it includes, for example Steam: 15 visits, counted in total, use within 15 days of the first visit. The desk opens Facilities, finds the member and taps Record visit. The app refuses with a plain reason when the package does not include it, it has ended, the visits are used or the window has passed. A trainer can undo their own entry for 15 minutes; the owner any time. Members see what is left under Account.

## Leads and the enquiry form

Only for gyms where the Veltrix team switched the module on. Leads are people who asked about joining but have not joined yet.

- **Adding.** The owner or a trainer opens Leads, Add lead, and enters name and mobile number. The app warns at once if the number is already a lead or already a member. The follow-up date defaults to today.
- **Following up.** The Follow-ups tab lists everyone due today or overdue with Call and WhatsApp buttons. After a call the person logs what was said and picks the next follow-up date (tomorrow, 3 days, a week, a date, or none). The first call or message moves New to Contacted. Stages are New, Contacted, Trial booked, Trial done, Joined and Lost. Lost needs a reason (price, far, timing, not interested, no response, other).
- **Joining.** Add as member opens the normal onboarding form with the name and number filled in. Once the member exists, the lead becomes Joined by itself, whether the member was added by staff or signed up from the join link.
- **Enquiry link and QR.** The owner opens Leads, Enquiry link and QR, picks where it will be used (Instagram, Facebook, Google, WhatsApp, poster) and copies the link or downloads the QR. A person who opens it enters name, number and what they want, and ticks that the gym may contact them. They land in the list as a new lead with a follow-up for today. If the same number enquires again, it is added to the existing lead's history (a lost lead comes back as New).
- **Numbers.** The owner's Numbers tab shows enquiries, how many joined, conversion, which source works and why people were lost.
- **Clean-up.** A lead marked Lost and untouched for a year is deleted by the daily job. The owner can delete any lead at any time.

## Plans (every 30 days)

Workout and diet are assigned for 30 days. A daily job refreshes them when the cycle ends; the trainer can review and edit. Members see "Today" in plain words.

## Owner day

Dashboard (members, revenue, activity mix, renewals due) → Members → Billing → Floor (who is in) → Requests (members' shop requests) → Store (stock and shelves) → Settings (packages, GST, logo, UPI scanner, team, location).

## Shop request

Member opens Shop, picks items and sends a request (nothing is charged online) → the owner and trainers see a card in Requests with a count in the menu → staff hand the items over, take the payment (cash, UPI scanner or card) and press "Handed over and paid" → the request closes, stock goes down and the sale is recorded. Staff can also decline; the member can cancel while it is waiting. A member can have at most five waiting requests.

## Paying by scanning

Owner adds a UPI ID (and optionally a scanner image) in Settings. A member chooses Pay by UPI on a package or a waiting request and scans. Veltrix cannot see the money arrive, so the desk checks their own UPI app and records the payment, which completes the membership or request.

## Trainer day

Dashboard (no money), Members, My clients, check-ins and messages, My shift.

## Veltrix team

Overview (gyms paid, on trial, really using, revenue) → Gyms (tabs: Trial, Subscribed, Suspended, Closed) → one gym: Tracker, Trial and billing, Features, Details and branding, Support. Monitoring shows uptime, errors and security events. Security sets up two-step sign-in.

### Trial to paid

Onboard a gym → it appears under Trial with its end date → extend if needed → record the gym's payment → Confirm subscription (plan, monthly fee, paid until) → it moves to Subscribed. Suspend signs everyone out at once; Reactivate restores access.

Invoicing a gym: after onboarding, "Create invoice" opens the gym's Invoices tab with the form ready (or open any gym, Invoices, New invoice). Pick Trial, Subscription, Setup or Other, check the lines and prices (before GST), add a setup fee line if needed, and create. Then Send on WhatsApp opens the chat with the gym's saved number and the invoice link filled in. Mark paid records the payment and moves "paid until"; Cancel keeps the number and switches the links off. Veltrix's own name, GSTIN, UPI ID and bank details are set under Invoices, Your details.

### Support session

Gym → Support → give a reason → opens the gym as its owner for 30 minutes with a banner; "Back to Veltrix" returns to the console.

## Erasing a member

Owner opens the member → Erase data → confirms. Personal and health data go; payments and invoices stay; the member can no longer sign in.
