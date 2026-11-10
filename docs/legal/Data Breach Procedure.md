> **TEMPLATE. Not legal advice.** Notification deadlines and forms under DPDP are set by the Rules; GDPR requires notice to the authority within 72 hours of becoming aware. Have the lawyer confirm current requirements and fill every [ ].

# Data Breach Procedure

A **personal data breach** is any loss, theft, unauthorised access, alteration or disclosure of personal data.

## 1. Roles

Incident lead: [NAME, PHONE]. Backup: [NAME]. Legal adviser: [NAME]. Communications: [NAME].

## 2. Detect

Sources: the Veltrix console (Monitoring and Security events: lockouts, failed 2FA, unusual support access), hosting alerts, user reports, a security researcher's email, a provider's notice.

## 3. Respond (first hour)

1. Write down the time and what was reported. Start an incident log.
2. **Contain**: suspend the affected gym (signs everyone out at once), rotate exposed keys (`SECRET_KEY` signs out everybody; also database, Razorpay, Gemini, WhatsApp keys as relevant), block the source, take a snapshot of logs.
3. **Assess**: what data, whose, how many people, how it happened, whether it is still happening, whether the data was readable (hashed PINs and encrypted phone numbers reduce the risk).
4. Fix the cause. Add a test.

## 4. Decide whether to notify

Notify unless the breach is unlikely to risk people's rights.

| Who | When | Content |
|---|---|---|
| Affected gym owners (we are their processor) | Without undue delay, within [48] hours of becoming aware | What happened, data involved, what we have done, what they should do |
| Data Protection Board of India | As the DPDP Rules prescribe [LAWYER: confirm timing and form] | Nature, extent, timing, likely impact, measures |
| EU/UK authority (if GDPR applies) | Within 72 hours of awareness where there is a risk | Art. 33 content |
| Affected people | Each gym (as controller) tells its members; we give the text. Direct notice is required where there is high risk | Plain language: what, what data, what to do, contact |
| Payment provider / police / CERT-In | As the law requires [LAWYER: CERT-In requires reporting certain incidents within 6 hours] | |

## 5. Recover and learn

Restore service, confirm the fix, write a short post-mortem (timeline, cause, impact, actions) within [7] days, update the risk list, and tell affected gyms what changed.

## 6. Record keeping

Keep every incident log for [5] years, including those not notified, with the reason.
