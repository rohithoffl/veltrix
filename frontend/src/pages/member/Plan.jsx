import { useSearchParams } from 'react-router-dom';
import { Icon } from '../../components/Icon';
import { PlanView } from '../../components/PlanView';
import { ErrorNote, PageHead, PageSkeleton, useToast } from '../../components/ui';
import { openPdf } from '../../lib/api';
import { date, shortDate } from '../../lib/format';
import { useApi } from '../../lib/useApi';
import { useFeature } from '../../lib/auth';

export default function Plan() {
  const [params] = useSearchParams();
  const toast = useToast();
  const canPdf = useFeature('plan_pdf');
  const contestOn = useFeature('contest_prep');
  const p = useApi('/coaching/plan');
  const contest = useApi(contestOn ? '/coaching/contest' : null);
  if (!p.data) return p.error ? <ErrorNote error={p.error} onRetry={p.reload} /> : <PageSkeleton />;
  const plan = p.data.plan;

  return (
    <>
      <PageHead title="My plan" sub={plan ? `Version ${plan.version}, ${plan.source === 'autopilot' ? 'made from your answers' : `from ${plan.sent_by_name || 'your coach'}`} on ${date(plan.sent_at)}.` : ' '}>
        {plan && canPdf && (
          <button className="secondary" onClick={() => openPdf('/coaching/plan.pdf', 'my-plan.pdf').catch((e) => toast(e.message, 'error'))}>
            <Icon name="download" size={17} className="" />Download PDF
          </button>
        )}
      </PageHead>
      {params.get('new') && plan && <div className="alert ok">Your plan is ready. Start with Day 1 at your next session.</div>}
      {p.data.pending_review && (
        <div className="alert info">Your coach is checking your new plan because you mentioned a health condition or pain. You'll get a message when it's ready.</div>
      )}
      {plan?.data?.basic && (
        <div className="alert info">This is your gym's starter plan. Gyms on Veltrix Pro give members a personalised plan with calorie targets and Indian meals.</div>
      )}
      {plan ? (
        <section className="panel"><PlanView data={plan.data} /></section>
      ) : !p.data.pending_review && (
        <div className="panel muted">No plan yet. Answer the questions from Account, and your plan arrives in about a minute.</div>
      )}
      {contest.data && (
        <section className="panel stack">
          <h3>Contest prep: {contest.data.division}, {date(contest.data.show_date)}</h3>
          {contest.data.rules_notes && <p className="small muted" style={{ whiteSpace: 'pre-wrap' }}>{contest.data.rules_notes}</p>}
          <div className="timeline">
            {contest.data.schedule.map((s) => (
              <div className="timeline-item" key={s.title}>
                <time dateTime={s.date}>{shortDate(s.date)}</time>
                <div><strong>{s.title}</strong><p className="small muted">{s.detail}</p></div>
              </div>
            ))}
          </div>
        </section>
      )}
    </>
  );
}
