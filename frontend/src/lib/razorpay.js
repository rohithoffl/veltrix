let loader = null;

function loadScript() {
  if (window.Razorpay) return Promise.resolve(true);
  if (!loader) {
    loader = new Promise((resolve) => {
      const s = document.createElement('script');
      s.src = 'https://checkout.razorpay.com/v1/checkout.js';
      s.onload = () => resolve(true);
      s.onerror = () => {
        loader = null;
        resolve(false);
      };
      document.body.appendChild(s);
    });
  }
  return loader;
}

/** order comes from our backend. Success here only means the browser saw it; the webhook confirms it. */
export async function payOnline(order, { name, onPaid, onFailed, onClosed }) {
  if (!(await loadScript())) throw new Error("Couldn't open the payment window. Check your connection.");
  const rzp = new window.Razorpay({
    key: order.key_id,
    amount: order.amount,
    currency: order.currency,
    order_id: order.order_id,
    name,
    description: order.description,
    handler: () => onPaid?.(),
    modal: { ondismiss: () => onClosed?.() },
    theme: { color: getComputedStyle(document.documentElement).getPropertyValue('--a').trim() || '#cda2e3' },
  });
  rzp.on('payment.failed', (r) => onFailed?.(r.error?.description || 'The payment did not go through.'));
  rzp.open();
}
