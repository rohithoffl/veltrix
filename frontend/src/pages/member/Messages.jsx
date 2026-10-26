import { Thread } from '../../components/Thread';
import { ErrorNote, PageHead, PageSkeleton } from '../../components/ui';
import { api } from '../../lib/api';
import { useApi } from '../../lib/useApi';

export default function Messages() {
  const t = useApi('/coaching/messages', { poll: 15000 });
  if (!t.data) return t.error ? <ErrorNote error={t.error} onRetry={t.reload} /> : <PageSkeleton />;
  return (
    <>
      <PageHead title="Messages" sub={t.data.coach_name ? `Your coach is ${t.data.coach_name}.` : 'Your gym\'s coaches read and reply here.'} />
      <section className="panel">
        <Thread messages={t.data.messages} mine="member" placeholder="Ask your coach anything about training or food"
          onSend={async (body) => { await api.post('/coaching/messages', { body }); await t.reload(true); }} />
      </section>
    </>
  );
}
