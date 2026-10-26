import { useEffect, useRef, useState } from 'react';
import { dateTime } from '../lib/format';
import { Icon } from './Icon';

/** A chat thread. `mine` is 'member' or 'coach': whose bubbles sit on the right. */
export function Thread({ messages, mine, onSend, placeholder = 'Write a message' }) {
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const end = useRef(null);
  useEffect(() => {
    end.current?.scrollIntoView({ block: 'end' });
  }, [messages.length]);

  async function send(e) {
    e.preventDefault();
    if (!text.trim()) return;
    setBusy(true);
    try {
      await onSend(text.trim());
      setText('');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stack">
      <div className="thread" style={{ maxHeight: '58vh', overflowY: 'auto' }}>
        {messages.length === 0 && <p className="muted" style={{ textAlign: 'center', padding: 24 }}>No messages yet. Say hello.</p>}
        {messages.map((m) => (
          <div key={m.id} className={`bubble ${m.sender_kind === 'system' ? 'system' : m.sender_kind === mine ? 'mine' : 'theirs'}`}>
            {m.body}
            <span className="meta">{m.sender_kind === 'system' ? 'Veltrix' : m.sender_kind === mine ? 'You' : m.sender_name}, {dateTime(m.created_at)}</span>
          </div>
        ))}
        <div ref={end} />
      </div>
      <form className="composer" onSubmit={send}>
        <textarea aria-label="Message" placeholder={placeholder} value={text} maxLength={2000} onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) send(e); }} />
        <button className="icon" disabled={busy || !text.trim()} aria-label="Send" style={{ width: 46, minHeight: 46 }}>
          <Icon name="send" size={18} className="" />
        </button>
      </form>
    </div>
  );
}
