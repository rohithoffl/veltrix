const inr = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 });
const inrExact = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', minimumFractionDigits: 2 });
const compact = new Intl.NumberFormat('en-IN', { notation: 'compact', maximumFractionDigits: 1 });

export const rupees = (inrAmount) => inr.format(inrAmount || 0);
export const paise = (p) => inr.format((p || 0) / 100);
export const paiseExact = (p) => inrExact.format((p || 0) / 100);
export const paiseCompact = (p) => `₹${compact.format((p || 0) / 100)}`;

export function date(d, opts = { day: 'numeric', month: 'short', year: 'numeric' }) {
  if (!d) return '—';
  const x = typeof d === 'string' && d.length === 10 ? new Date(`${d}T00:00:00`) : new Date(d);
  return x.toLocaleDateString('en-IN', opts);
}
export const shortDate = (d) => date(d, { day: 'numeric', month: 'short' });
export function time(d) {
  if (!d) return '—';
  return new Date(d).toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' });
}
export function dateTime(d) {
  if (!d) return '—';
  return `${shortDate(d)}, ${time(d)}`;
}
export function ago(d) {
  if (!d) return 'never';
  const s = (Date.now() - new Date(d).getTime()) / 1000;
  if (s < 60) return 'just now';
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  const days = Math.floor(s / 86400);
  return days === 1 ? 'yesterday' : `${days} days ago`;
}
/** For calendar dates (YYYY-MM-DD): today, yesterday, or N days ago. */
export function daysAgo(d) {
  if (!d) return 'never';
  const then = new Date(`${String(d).slice(0, 10)}T00:00:00`);
  const now = new Date();
  now.setHours(0, 0, 0, 0);
  const n = Math.round((now - then) / 86400000);
  if (n <= 0) return 'today';
  if (n === 1) return 'yesterday';
  return `${n} days ago`;
}

export function initials(name = '') {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join('') || '?';
}
const AVATAR = ['#cda2e3', '#f2c46d', '#7fd4a8', '#9cc4ff', '#ffb38a', '#e8a5c8'];
export function avatarColor(seed = '') {
  let h = 0;
  for (const ch of seed) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  return AVATAR[h % AVATAR.length];
}
export const METHOD_LABEL = { cash: 'Cash', upi: 'UPI', card: 'Card', bank: 'Bank transfer', razorpay: 'Online' };
export const PURPOSE_LABEL = { membership: 'Membership', pt: 'Personal training', activity: 'Class or activity', fridge: 'Store', other: 'Other' };
export function plural(n, word, many = `${word}s`) {
  return `${n} ${n === 1 ? word : many}`;
}
