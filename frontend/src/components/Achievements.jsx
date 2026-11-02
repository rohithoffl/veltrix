import { useState } from 'react';
import { api } from '../lib/api';
import { date } from '../lib/format';
import { LEVEL_STYLE } from '../lib/play';
import { useApi } from '../lib/useApi';
import { Icon } from './Icon';
import { Meter, Modal, useToast } from './ui';

/** Freezes banked (snowflakes) and progress to the next one. */
export function Freezes({ streak }) {
  return (
    <div className="stack-sm">
      <div className="row" style={{ gap: 6 }}>
        {[0, 1].map((i) => (
          <span key={i} className={`freeze ${i < streak.freezes ? 'on' : ''}`} title={i < streak.freezes ? 'Streak freeze ready' : 'Empty'}>
            <Icon name="snow" size={18} className="" />
          </span>
        ))}
        <span className="small muted" style={{ marginLeft: 6 }}>{streak.freezes} of 2 streak freezes</span>
      </div>
      {streak.freezes < 2 && (
        <span className="tiny muted">{streak.freeze_every - streak.freeze_progress} more counted days to earn the next one</span>
      )}
    </div>
  );
}

/** Level ring with XP progress to the next level. */
export function LevelCard({ level, onShare }) {
  const color = LEVEL_STYLE[level.name]?.color;
  const pct = level.next_at ? Math.round(((level.xp - level.floor) / (level.next_at - level.floor)) * 100) : 100;
  return (
    <div className="level-card">
      <span className="level-big" style={{ '--lv': color, '--pct': pct }}><span>{level.level}</span></span>
      <div className="stack-sm grow">
        <span className="row" style={{ gap: 8 }}><strong style={{ fontSize: 20, color }}>{level.name}</strong><span className="small muted">{level.xp} XP</span></span>
        {level.next_at ? (
          <>
            <Meter value={pct / 100} />
            <span className="tiny muted">{level.next_at - level.xp} XP to {level.next_name}. Visits, counted workouts, check-ins, records and renewals all add XP.</span>
          </>
        ) : <span className="tiny muted">The top level. Legendary.</span>}
      </div>
      {onShare && level.level > 1 && <button type="button" className="ghost small" onClick={onShare}><Icon name="share" size={16} className="" />Share</button>}
    </div>
  );
}

export function BadgeGrid({ badges, compact = false, onShare }) {
  const list = compact ? badges.filter((b) => b.earned_at) : badges;
  if (compact && !list.length) return <p className="small muted">No badges yet. The first one comes with the first check-in.</p>;
  return (
    <div className={`badge-grid${compact ? ' compact' : ''}`}>
      {list.map((b) => (
        <div key={b.key} className={`badge-tile ${b.earned_at ? 'earned' : ''}`} title={b.how}>
          <span className="badge-medal"><Icon name="medal" size={compact ? 20 : 26} className="" /></span>
          <strong>{b.name}</strong>
          {!compact && <span className="tiny muted">{b.earned_at ? `Earned ${date(b.earned_at, { day: 'numeric', month: 'short' })}` : b.how}</span>}
          {!compact && !b.earned_at && b.target > 1 && <Meter value={b.progress / b.target} />}
          {!compact && b.earned_at && onShare && (
            <button type="button" className="quiet small" style={{ alignSelf: 'flex-start', padding: '2px 0', minHeight: 0 }} onClick={() => onShare(b)}>
              <Icon name="share" size={14} className="" />Share
            </button>
          )}
        </div>
      ))}
    </div>
  );
}

export function RewardProgress({ rewards, streak }) {
  if (!rewards.length) return null;
  return (
    <div className="stack">
      {rewards.map((r) => (
        <div key={r.id} className="stack-sm">
          <div className="row-between small">
            <span className="row" style={{ gap: 8, flexWrap: 'nowrap', alignItems: 'flex-start' }}>
              <span style={{ marginTop: 2 }}><Icon name="gift" size={16} className="" /></span>
              <span><strong>{r.name}</strong>: {r.gift_text || (r.gift === 'store_item' ? 'a free store item' : 'a reward')}</span>
            </span>
            <span className="num muted nowrap">{r.progress} of {r.threshold} {r.kind === 'streak' ? 'days' : 'visits'}</span>
          </div>
          <Meter value={r.progress / r.threshold} />
          {r.kind === 'streak' && streak.current === 0 && <span className="tiny muted">Starts counting with your next streak.</span>}
        </div>
      ))}
    </div>
  );
}

/** Staff: a member's badges and rewards, with a button to hand over an earned reward. */
export function MemberRewardsPanel({ memberId }) {
  const a = useApi(`/members/${memberId}/achievements`);
  const items = useApi('/shop/items');
  const toast = useToast();
  const [giving, setGiving] = useState(null);
  const [item, setItem] = useState('');
  if (!a.data) return null;
  const open = a.data.earned_rewards.filter((r) => r.status === 'earned');

  async function give() {
    try {
      const res = await api.post(`/member-rewards/${giving.id}/give`, { item_id: giving.gift === 'store_item' ? item : null });
      toast(res.item_name ? `Reward handed over: ${res.item_name}` : 'Reward handed over');
      setGiving(null);
      a.reload();
      items.reload();
    } catch (e) {
      toast(e.message, 'error');
    }
  }

  return (
    <section className="panel stack">
      <div className="row-between">
        <h3>Level, badges and rewards</h3>
        <Freezes streak={a.data.streak} />
      </div>
      <LevelCard level={a.data.level} />
      {open.map((r) => (
        <div className="alert ok" key={r.id} style={{ alignItems: "center" }}>
          <span className="grow"><strong>{r.name}</strong> earned on {date(r.earned_on)}: {r.gift_text || 'a reward'}.</span>
          <button className="small" onClick={() => { setGiving(r); setItem(''); }}>Give reward</button>
        </div>
      ))}
      <BadgeGrid badges={a.data.badges} compact />
      {a.data.earned_rewards.filter((r) => r.status === 'given').map((r) => (
        <p className="small muted" key={r.id}>{r.name}: handed over {date(r.given_at)}{r.item_name ? ` (${r.item_name})` : ''}.</p>
      ))}
      {giving && (
        <Modal title={`Give "${giving.name}"`} subtitle={giving.gift_text} narrow onClose={() => setGiving(null)}>
          <div className="stack">
            {giving.gift === 'store_item' && (
              <label className="field">Item they chose
                <select value={item} onChange={(e) => setItem(e.target.value)}>
                  <option value="">Pick an item</option>
                  {(items.data || []).filter((i) => i.stock > 0).map((i) => <option key={i.id} value={i.id}>{i.name} ({i.stock} left)</option>)}
                </select>
              </label>
            )}
            <p className="small muted">{giving.gift === 'store_item' ? 'One of this item comes off the stock. Nothing is charged.' : 'Marks the reward as handed over.'}</p>
            <div className="form-actions">
              <button type="button" className="ghost" onClick={() => setGiving(null)}>Cancel</button>
              <button onClick={give} disabled={giving.gift === 'store_item' && !item}>Hand over</button>
            </div>
          </div>
        </Modal>
      )}
    </section>
  );
}
