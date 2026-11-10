> **TEMPLATE. Not legal advice.** Lawyer to confirm each basis.

# Legal Basis for Processing

DPDP Act (India) allows processing for a lawful purpose with **consent**, or for specified **legitimate uses**. GDPR (if applicable) lists six bases. This table maps each Veltrix activity to the basis we rely on.

| Activity | DPDP | GDPR (if applicable) | Notes |
|---|---|---|---|
| Creating an account, signing in | Consent given at join; voluntary provision for the service | Contract | PIN and password stored only as hashes |
| Membership, packages, attendance | Consent; service the member asked for | Contract | |
| Workout and diet plans from profile answers | Consent (specific, at onboarding) | Explicit consent (health data, Art. 9) | Health and injury notes are optional |
| Body measurements, progress photos | Consent, optional | Explicit consent | Member or trainer adds only with the member's agreement |
| Location check at check-in | Consent | Legitimate interests / consent | Used only to confirm presence at the gym |
| Payments and invoices | Legal obligation (tax and accounting records) and the service | Contract; legal obligation | Kept even after erasure |
| WhatsApp messages (welcome, renewal, invoice link) | **Separate** opt-in consent | Consent | Member can withdraw in Account. Invoice links use wa.me: staff tap send. Automatic welcome and renewal messages happen only if the gym turns the WhatsApp API on |
| Security logs, throttling, audit log | Legitimate use: security and fraud prevention | Legitimate interests | |
| Service quality and usage counts per gym | Legitimate use | Legitimate interests | No profiling of individuals |
| Plan wording by AI | Same consent as plans | Same | Anonymous profile only |
| Marketing from Veltrix to gym owners | Consent | Consent / legitimate interests (B2B) | Opt-out in every message |

## Consent requirements to keep

Free, specific, informed, unambiguous, with a clear affirmative action, in plain language, and as easy to withdraw as to give. Store when consent was given (`users.consent_at`; WhatsApp opt-in is stored separately). Do not bundle optional consents (WhatsApp, photos) into the main sign-up consent.
