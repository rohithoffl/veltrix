/** Wording for leads, shared by the Leads screens. The server owns the keys; these are only the labels. */
export const SOURCE_LABEL = {
  walk_in: 'Walk-in', phone_call: 'Phone call', instagram: 'Instagram', facebook: 'Facebook', google: 'Google',
  whatsapp: 'WhatsApp', poster: 'Poster / QR', referral: 'Referral', website: 'Website', enquiry_form: 'Enquiry form', other: 'Other',
};
export const REASON_LABEL = {
  price: 'Too expensive', location: 'Too far', timing: 'Timing does not suit', not_interested: 'Not interested',
  no_response: 'No response', other: 'Other reason',
};
export const STAGE_TONE = { new: 'orchid', contacted: '', trial_booked: 'warn', trial_done: 'warn', joined: 'good', lost: 'bad' };
export const KIND_LABEL = { created: 'Added', call: 'Call', whatsapp: 'WhatsApp', visit: 'Visited the gym', note: 'Note', stage: 'Stage', reenquired: 'Enquired again', joined: 'Joined' };

/** Channels the owner can tag a link with, so the Numbers tab shows which one brings people in. */
export const LINK_CHANNELS = [
  { key: '', label: 'General' }, { key: 'instagram', label: 'Instagram' }, { key: 'facebook', label: 'Facebook' },
  { key: 'google', label: 'Google' }, { key: 'whatsapp', label: 'WhatsApp' }, { key: 'poster', label: 'Poster / front desk' },
];

export const isoDay = (d) => d.toLocaleDateString('en-CA');
export function inDays(n) {
  const d = new Date();
  d.setDate(d.getDate() + n);
  return isoDay(d);
}
