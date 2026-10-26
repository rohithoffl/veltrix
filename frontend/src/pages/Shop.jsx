import { useCallback, useEffect, useMemo, useState } from 'react';
import { api } from '../api';
import { payWithRazorpay } from '../razorpay';

export default function Shop({ token }) {
  const [items, setItems] = useState(null);
  const [cart, setCart] = useState({}); // { itemId: qty }
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    api('/shop/items', { token }).then(setItems).catch((e) => setError(e.message));
  }, [token]);

  useEffect(() => {
    load();
  }, [load]);

  const { count, total } = useMemo(() => {
    if (!items) return { count: 0, total: 0 };
    return items.reduce(
      (acc, item) => {
        const qty = cart[item.id] || 0;
        acc.count += qty;
        acc.total += qty * item.price_inr;
        return acc;
      },
      { count: 0, total: 0 },
    );
  }, [items, cart]);

  function change(item, delta) {
    setCart((prev) => {
      const next = { ...prev };
      const qty = (prev[item.id] || 0) + delta;
      if (qty <= 0) delete next[item.id];
      else if (qty <= item.stock) next[item.id] = qty;
      return next;
    });
  }

  async function checkout() {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const body = { items: Object.entries(cart).map(([item_id, qty]) => ({ item_id, qty })) };
      const order = await api('/shop/checkout', { method: 'POST', token, body });
      await payWithRazorpay({
        order,
        description: 'Fridge Store order',
        onSuccess: () => {
          setCart({});
          setNotice('Payment received. Stock updates once Razorpay confirms it, usually within seconds.');
          setTimeout(load, 4000);
        },
        onFailure: (msg) => setError(msg),
        onDismiss: () => setBusy(false),
      });
    } catch (e) {
      setError(e.message);
      load(); // stock may have changed
    } finally {
      setBusy(false);
    }
  }

  if (!items) return <p>{error || 'Loading…'}</p>;

  return (
    <section>
      <h2>Fridge Store</h2>
      {error && <p className="error">{error}</p>}
      {notice && <p className="notice">{notice}</p>}
      {items.length === 0 && <p className="muted">Nothing in stock yet.</p>}

      <div className="grid">
        {items.map((item) => {
          const qty = cart[item.id] || 0;
          const outOfStock = item.stock === 0;
          return (
            <div className="product" key={item.id}>
              <strong>{item.name}</strong>
              <span className="price">₹{item.price_inr}</span>
              <span className="muted">{outOfStock ? 'Out of stock' : `${item.stock} left`}</span>
              {outOfStock ? (
                <button disabled>Unavailable</button>
              ) : qty === 0 ? (
                <button onClick={() => change(item, 1)}>ADD</button>
              ) : (
                <div className="stepper">
                  <button onClick={() => change(item, -1)}>−</button>
                  <span>{qty}</span>
                  <button onClick={() => change(item, 1)} disabled={qty >= item.stock}>+</button>
                </div>
              )}
            </div>
          );
        })}
      </div>

      {count > 0 && (
        <div className="cart-bar">
          <div>
            <div className="muted" style={{ fontWeight: 600 }}>{count} ITEM{count > 1 ? 'S' : ''}</div>
            <div style={{ fontSize: 20, fontWeight: 700 }}>₹{total}</div>
          </div>
          <button className="accent" onClick={checkout} disabled={busy}>
            {busy ? 'Opening…' : 'Checkout'}
          </button>
        </div>
      )}
      {count > 0 && <div style={{ height: 90 }} />}
    </section>
  );
}
