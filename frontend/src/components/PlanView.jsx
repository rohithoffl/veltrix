import { useState } from 'react';
import { Segmented } from './ui';

export function Targets({ t }) {
  return (
    <div className="stack-sm">
      <div className="macro-row">
        <div className="macro"><span>Calories</span><strong>{t.calories}</strong> <span style={{ display: 'inline' }}>kcal</span></div>
        <div className="macro"><span>Protein</span><strong>{t.protein_g}</strong> <span style={{ display: 'inline' }}>g</span></div>
        <div className="macro"><span>Carbs</span><strong>{t.carbs_g}</strong> <span style={{ display: 'inline' }}>g</span></div>
        <div className="macro"><span>Fat</span><strong>{t.fat_g}</strong> <span style={{ display: 'inline' }}>g</span></div>
      </div>
      {t.note && <p className="small muted">{t.note}</p>}
    </div>
  );
}

export function Training({ training }) {
  const [day, setDay] = useState(0);
  const d = training.days[day] || training.days[0];
  return (
    <div className="stack">
      <div className="row-between">
        <h3>Training: {training.split_name}</h3>
        {training.days.length > 1 && (
          <Segmented label="Training day" value={day} onChange={setDay}
            options={training.days.map((x, i) => ({ value: i, label: `Day ${i + 1}` }))} />
        )}
      </div>
      <p className="small muted">{training.note}</p>
      <div className="table-wrap">
        <table className="exercise-table">
          <caption className="sr-only">{d.title}</caption>
          <thead><tr><th>{d.title.replace(/^Day \d+: /, '')}</th><th className="right">Sets</th><th>Reps</th><th>Main muscle</th></tr></thead>
          <tbody>
            {d.exercises.map((e, i) => (
              <tr key={`${e.name}-${i}`}>
                <td>{e.name}</td>
                <td className="right num">{e.sets}</td>
                <td className="nowrap">{e.reps}</td>
                <td className="muted">{e.muscle}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function Meals({ meals }) {
  if (!meals) return null;
  return (
    <div className="stack">
      <h3>Meals: {meals.diet_label}</h3>
      <div className="grid-2">
        {meals.meals.map((m) => (
          <div key={m.name} className="panel" style={{ background: 'var(--bg-deep)', padding: 16 }}>
            <div className="row-between"><strong>{m.name}</strong><span className="small muted">{m.kcal} kcal, {m.protein_g} g protein</span></div>
            <ul style={{ margin: '8px 0 0', paddingLeft: 18, color: 'var(--text-2)' }}>
              {m.items.map((it, i) => <li key={i}>{it.amount} {it.name}</li>)}
            </ul>
          </div>
        ))}
      </div>
      <p className="small muted">{meals.note}</p>
    </div>
  );
}

/** Plain-language plan for the simple screens: one day at a time, big type, no tables or macros. */
function SimplePlan({ data }) {
  const [day, setDay] = useState(0);
  const days = data.training?.days || [];
  const d = days[day] || days[0];
  return (
    <div className="simple-plan">
      {data.coach_notes && <div className="simple-card"><strong>From your coach</strong><p>{data.coach_notes}</p></div>}
      {data.about && <p className="simple-lede">{data.about}</p>}

      <section>
        <h2>Exercise</h2>
        {days.length > 1 && (
          <div className="simple-days" role="tablist" aria-label="Choose a day">
            {days.map((x, i) => (
              <button key={i} type="button" role="tab" aria-selected={i === day} className={i === day ? 'on' : ''} onClick={() => setDay(i)}>
                Day {i + 1}
              </button>
            ))}
          </div>
        )}
        {d && (
          <>
            <h3>{d.title.replace(/^Day \d+: /, '')}</h3>
            <ol className="simple-steps">
              {d.exercises.map((e, i) => (
                <li key={`${e.name}-${i}`}>
                  <strong>{e.name}</strong>
                  <span>{e.how || `${e.sets} rounds of ${e.reps} times`}</span>
                </li>
              ))}
            </ol>
          </>
        )}
        <p className="simple-note">{data.training?.note}</p>
      </section>

      {data.meals && (
        <section>
          <h2>What to eat</h2>
          {data.targets?.note && <p className="simple-note">{data.targets.note}</p>}
          {data.meals.meals.map((m) => (
            <div className="simple-card" key={m.name}>
              <strong>{m.name}</strong>
              <ul>{m.items.map((it, i) => <li key={i}>{it.amount} {it.name}</li>)}</ul>
            </div>
          ))}
          <p className="simple-note">{data.meals.note}</p>
        </section>
      )}
      {data.disclaimer && <p className="simple-note">{data.disclaimer}</p>}
    </div>
  );
}

export function PlanView({ data }) {
  if (data.simple) return <SimplePlan data={data} />;
  return (
    <div className="stack-lg">
      {data.coach_notes && (
        <div className="alert info"><span><strong>From your coach:</strong> {data.coach_notes}</span></div>
      )}
      {data.about && <p className="muted">{data.about}</p>}
      {data.targets && <div className="stack"><h3>Daily targets</h3><Targets t={data.targets} /></div>}
      <Training training={data.training} />
      <Meals meals={data.meals} />
      {data.disclaimer && <p className="tiny faint">{data.disclaimer}</p>}
    </div>
  );
}

/** Coach editor: targets, every exercise's sets/reps/name, and notes. */
export function PlanEditor({ data, onSave, onCancel, busy }) {
  const [t, setT] = useState({ ...data.targets });
  const [days, setDays] = useState(data.training.days.map((d) => ({ ...d, exercises: d.exercises.map((e) => ({ ...e })) })));
  const [note, setNote] = useState(data.training.note || '');
  const [notes, setNotes] = useState(data.coach_notes || '');
  const upd = (di, ei, k, v) => setDays((ds) => ds.map((d, i) => (i !== di ? d : { ...d, exercises: d.exercises.map((e, j) => (j !== ei ? e : { ...e, [k]: v })) })));
  const remove = (di, ei) => setDays((ds) => ds.map((d, i) => (i !== di ? d : { ...d, exercises: d.exercises.filter((_, j) => j !== ei) })));
  const add = (di) => setDays((ds) => ds.map((d, i) => (i !== di ? d : { ...d, exercises: [...d.exercises, { name: '', muscle: '', equipment: '', sets: 3, reps: '8 to 12' }] })));

  function submit(e) {
    e.preventDefault();
    onSave({
      targets: { ...t, calories: Number(t.calories), protein_g: Number(t.protein_g), carbs_g: Number(t.carbs_g), fat_g: Number(t.fat_g) },
      training: { split_name: data.training.split_name, note, days: days.map((d) => ({ title: d.title, exercises: d.exercises.filter((x) => x.name.trim()).map((x) => ({ ...x, sets: Number(x.sets) })) })) },
      coach_notes: notes,
    });
  }

  return (
    <form className="stack-lg" onSubmit={submit}>
      <div className="stack">
        <h3>Daily targets</h3>
        <div className="form-grid">
          {[['calories', 'Calories (kcal)'], ['protein_g', 'Protein (g)'], ['carbs_g', 'Carbs (g)'], ['fat_g', 'Fat (g)']].map(([k, l]) => (
            <label key={k} className="field">{l}<input type="number" value={t[k]} onChange={(e) => setT({ ...t, [k]: e.target.value })} required /></label>
          ))}
        </div>
      </div>
      <div className="stack">
        <h3>Training</h3>
        <label className="field">Note for the member<textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} style={{ minHeight: 60 }} /></label>
        {days.map((d, di) => (
          <div key={di} className="panel" style={{ background: 'var(--bg-deep)' }}>
            <strong>{d.title}</strong>
            <div className="table-wrap" style={{ marginTop: 8 }}>
              <table>
                <thead><tr><th>Exercise</th><th>Sets</th><th>Reps</th><th /></tr></thead>
                <tbody>
                  {d.exercises.map((x, ei) => (
                    <tr key={ei}>
                      <td><input aria-label="Exercise" value={x.name} onChange={(e) => upd(di, ei, 'name', e.target.value)} style={{ minHeight: 38, padding: '7px 10px' }} /></td>
                      <td style={{ width: 90 }}><input aria-label="Sets" type="number" min="1" max="10" value={x.sets} onChange={(e) => upd(di, ei, 'sets', e.target.value)} style={{ minHeight: 38, padding: '7px 10px' }} /></td>
                      <td style={{ width: 130 }}><input aria-label="Reps" value={x.reps} onChange={(e) => upd(di, ei, 'reps', e.target.value)} style={{ minHeight: 38, padding: '7px 10px' }} /></td>
                      <td style={{ width: 50 }}><button type="button" className="quiet small" onClick={() => remove(di, ei)} aria-label={`Remove ${x.name}`}>✕</button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <button type="button" className="quiet small" onClick={() => add(di)} style={{ marginTop: 6 }}>Add exercise</button>
          </div>
        ))}
      </div>
      <label className="field">Notes from you <span className="hint">Shown at the top of their plan</span>
        <textarea rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} maxLength={3000} /></label>
      <div className="form-actions">
        <button type="button" className="ghost" onClick={onCancel}>Cancel</button>
        <button disabled={busy}>{busy ? 'Saving…' : 'Save as draft'}</button>
      </div>
    </form>
  );
}
