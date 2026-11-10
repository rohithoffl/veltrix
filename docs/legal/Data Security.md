> **TEMPLATE.** The technical detail is in `docs/Security.md`; this is the customer-facing statement. Do not claim a measure here that the software does not have. A lawyer should review the wording.

# Data Security Statement

Veltrix protects personal data with reasonable technical and organisational measures:

## Technical

- **Encryption in transit**: all traffic uses HTTPS (HSTS enabled).
- **Sign-in details**: PINs and passwords are stored only as salted hashes, never in readable form. Password rules require letters and numbers and refuse common passwords.
- **Phone numbers**: stored as a hash for lookup plus an encrypted copy.
- **Separation between gyms**: every request is limited to the signed-in person's own gym; the database also has row-level security switched on for every table.
- **Roles**: members see only their own data; trainers cannot see money; owners see only their gym.
- **Session control**: suspending a gym or changing sign-in details signs old sessions out immediately.
- **Abuse protection**: repeated wrong sign-ins are locked out for a while; failed and suspicious sign-ins are logged.
- **Browser protection**: a strict Content-Security-Policy, frame blocking and other security headers.
- **Uploads**: images are checked and re-encoded; only PNG, JPEG and WebP up to 1 MB.
- **Payments**: card and UPI details never touch Veltrix; amounts are checked on the server and payment confirmations are signature-verified.
- **Veltrix team access**: optional two-step sign-in with an authenticator app; support access to a gym needs a written reason, lasts 30 minutes, cannot change the owner's sign-in details and is logged.
- **Monitoring**: request, error and uptime monitoring; an audit log of important actions.
- **Dependencies**: kept up to date and scanned for known vulnerabilities before release.

## Organisational

- Access to production is limited to the Veltrix team and protected by strong passwords and two-step sign-in.
- Keys are held in the hosting providers' protected settings, not in code, and are rotated if exposed.
- Incidents follow the Data Breach Procedure.

## Limits

No system is completely secure. Backups on free hosting tiers are limited; the gym should keep its own exports of critical records. Independent penetration testing: [DATE / NOT YET DONE].

## Report a concern

[SECURITY EMAIL]. Please do not publish details until we have fixed the issue.
