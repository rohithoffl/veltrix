> **TEMPLATE. Not legal advice.** Confirm each provider's current terms, data-processing addendum and server locations before publishing. Locations below are what the project was configured with at the time of writing and must be re-checked.

# Third-Party Disclosure (Sub-processors)

Veltrix shares personal data only with the providers below, only for the purpose shown. We do not sell data.

| Provider | Purpose | Personal data involved | Location (verify) | Status |
|---|---|---|---|---|
| Supabase | Database hosting | All application data (phone numbers are stored hashed and encrypted) | eu-west-1 (Ireland) | Always |
| Render | Application hosting | Data in transit, logs (request path, status, IDs, IP) | Singapore | Always |
| Vercel | Web app hosting and CDN | Page requests (IP address) | Global edge | Always |
| GitHub | Code hosting and the 10-minute health ping | No member data | USA | Always |
| Razorpay | Online payments | Amount, order ID, payer details entered in Razorpay's window | India | Only if the gym turns on online payments (test mode for now) |
| Google (Gemini API) | Wording of workout and diet plans | Anonymous profile only: age, sex, height, weight, goal, experience, days, diet, health and pain flags. **Never** name, phone or gym | USA / global | Only if `PLAN_ENGINE` uses AI; otherwise a built-in rules engine is used |
| Meta (WhatsApp Business) or Twilio | Automatic welcome and renewal messages | Phone number, first name, message text | Global | Only if the gym enables the WhatsApp API (on hold) |
| WhatsApp (wa.me link) | Staff send an invoice link from their own phone | Link containing a signed, expiring invoice token | n/a | User-initiated |

## Notes

- The health and pain flags in the Gemini request are health data even without a name. Obtain explicit consent for this at onboarding, or keep the rules engine. [LAWYER]
- Before adding any provider (analytics, email, SMS, error tracking), add it here, update the Privacy Policy and the DPA, and give gyms notice.
- Obtain each provider's data processing agreement and keep a copy.
- Cross-border transfers: see Privacy Policy section 5.
