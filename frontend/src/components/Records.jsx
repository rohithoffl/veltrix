import { useState } from 'react';
import { api } from '../lib/api';
import { date } from '../lib/format';
import { confetti, formatRecord } from '../lib/play';
import { useApi } from '../lib/useApi';
import { Icon } from './Icon';
import { ShareCardModal } from './ShareCard';
import { Modal, useToast } from './ui';

function parseValue(raw, unit) {
  if (unit === 'seconds' && raw.includes(':')) {
    const [m, s] = raw.split(':').map(Number);
    return m * 60 + (s || 0);
  }
  return Number(raw);
}

/**
 * Personal records. `memberId` = staff view of a client; without it, the signed-in member's own records.
 * A new best gets confetti (and, for members, a shareable card).
 */
export function RecordsPanel({ memberId, compact = false }) {
  const base = memberId ? `/members/${memberId}/records` : '/me/records';
  const list = useApi(base);
  const ex = useApi('/records/exercises');
  const toast = useToast();
  const [adding, setAdding] = useState(false);
  const [f, setF] = useState({ exercise: 'squat', value: '', reps: '' });
  const [celebrate, setCelebrate] = useState(null);
  const [share, setShare] = useState(null);
  const exercises = ex.data || [];
  const current = exercises.find((e) => e.key === f.exercise);

  async function save(e) {
    e.preventDefault();
    try {
      const res = await api.post(base, { exercise: f.exercise, value: parseValue(String(f.value), current.unit), reps: f.reps ? Number(f.reps) : null });
      setAdding(false);
      list.reload();
      if (res.is_best) {
        confetti();
        setCelebrate({ ...res, label: current.label, unit: current.unit, value: parseValue(String(f.value), current.unit) });
      } else {
        toast('Saved. Not a new best this time; keep going.');
      }
      setF({ ...f, value: '', reps: '' });
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  const rows = list.data || [];
  return (
    <section className="panel stack">
      <div className="row-between">
        <h3>Personal records</h3>
        <button className="secondary small" onClick={() => setAdding(true)}><Icon name="plus" size={16} className="" />Log a result</button>
      </div>
      {rows.length === 0 ? (
        <p className="small muted">{memberId ? 'None yet. Log a lift or a run after a test set.' : 'Log your best squat, deadlift, pull-ups or 5 km time. Every new best earns XP.'}</p>
      ) : (
        <div className="record-grid">
          {rows.map((r) => {
            const prev = r.history.filter((h) => h.id !== r.best.id);
            const first = r.history[r.history.length - 1];
            return (
              <div className="record-tile" key={r.exercise}>
                <span className="small muted">{r.label}</span>
                <strong className="record-value">{formatRecord(r.best.value, r.unit)}</strong>
                <span className="tiny muted">
                  Best on {date(r.best.recorded_on, { day: 'numeric', month: 'short' })}
                  {prev.length > 0 && first.id !== r.best.id ? `, started at ${formatRecord(first.value, r.unit)}` : ''}
                </span>
                {!compact && r.history.length > 1 && (
                  <span className="record-spark" aria-hidden="true">
                    {[...r.history].reverse().slice(-8).map((h) => <i key={h.id} className={h.is_best ? 'best' : ''} />)}
                  </span>
                )}
              </div>
            );
          })}
        </div>
      )}
      {adding && (
        <Modal title="Log a result" subtitle={memberId ? 'Record a test set or a timed run for this client.' : 'Your heaviest clean lift, most reps, or fastest time.'} narrow onClose={() => setAdding(false)}>
          <form className="stack" onSubmit={save}>
            <label className="field">Exercise
              <select value={f.exercise} onChange={(e) => setF({ ...f, exercise: e.target.value })}>
                {exercises.map((x) => <option key={x.key} value={x.key}>{x.label}</option>)}
              </select>
            </label>
            {current && (
              <div className="form-grid">
                <label className="field">{current.unit === 'kg' ? 'Weight (kg)' : current.unit === 'reps' ? 'Reps' : 'Time (min:sec)'}
                  <input value={f.value} onChange={(e) => setF({ ...f, value: e.target.value })} required inputMode="decimal"
                    placeholder={current.unit === 'seconds' ? '25:30' : current.unit === 'kg' ? '80' : '12'} pattern={current.unit === 'seconds' ? '\\d+(:\\d{1,2})?' : '\\d+(\\.\\d+)?'} />
                </label>
                {current.unit === 'kg' && (
                  <label className="field">Reps <span className="hint">Optional</span><input type="number" min="1" max="100" value={f.reps} onChange={(e) => setF({ ...f, reps: e.target.value })} /></label>
                )}
              </div>
            )}
            <div className="form-actions"><button type="button" className="ghost" onClick={() => setAdding(false)}>Cancel</button><button>Save</button></div>
          </form>
        </Modal>
      )}
      {celebrate && (
        <Modal title="New personal record!" narrow onClose={() => setCelebrate(null)}>
          <div className="stack" style={{ textAlign: 'center', alignItems: 'center' }}>
            <span className="dots ember" style={{ fontSize: 56 }}>{formatRecord(celebrate.value, celebrate.unit)}</span>
            <p><strong>{celebrate.label}</strong>{celebrate.previous_best !== null ? `, up from ${formatRecord(celebrate.previous_best, celebrate.unit)}` : ', your first one on record'}. +25 XP.</p>
            <div className="form-actions" style={{ width: '100%' }}>
              <button type="button" className="ghost" onClick={() => setCelebrate(null)}>Close</button>
              {!memberId && (
                <button type="button" onClick={() => { setShare({ kicker: 'New personal record', title: celebrate.label, big: formatRecord(celebrate.value, celebrate.unit) }); setCelebrate(null); }}>
                  <Icon name="share" size={18} className="" />Share
                </button>
              )}
            </div>
          </div>
        </Modal>
      )}
      {share && <ShareCardModal card={share} onClose={() => setShare(null)} />}
    </section>
  );
}
