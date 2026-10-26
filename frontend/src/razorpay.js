let scriptPromise = null;

function loadRazorpayScript() {
  if (window.Razorpay) return Promise.resolve(true);
  if (!scriptPromise) {
    scriptPromise = new Promise((resolve) => {
      const script = document.createElement('script');
      script.src = 'https://checkout.razorpay.com/v1/checkout.js';
      script.onload = () => resolve(true);
      script.onerror = () => {
        scriptPromise = null;
        resolve(false);
      };
      document.body.appendChild(script);
    });
  }
  return scriptPromise;
}

/**
 * order comes from our backend: { key_id, order_id, amount (paise), currency }.
 * onSuccess only means the browser saw a success. The server confirms the payment through
 * the webhook, so the UI should refresh after a short delay.
 */
export async function payWithRazorpay({ order, description, onSuccess, onFailure, onDismiss }) {
  const loaded = await loadRazorpayScript();
  if (!loaded) throw new Error('Could not load the payment window. Check your connection.');

  const rzp = new window.Razorpay({
    key: order.key_id,
    amount: order.amount,
    currency: order.currency,
    order_id: order.order_id,
    name: 'Veltrix',
    description,
    handler: () => onSuccess?.(),
    modal: { ondismiss: () => onDismiss?.() },
    theme: { color: '#c4a1e8' },
  });
  rzp.on('payment.failed', (resp) => onFailure?.(resp.error?.description || 'Payment failed'));
  rzp.open();
}
