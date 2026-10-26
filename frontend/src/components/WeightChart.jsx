import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { shortDate } from '../lib/format';

export function WeightChart({ checkins }) {
  const data = [...checkins].sort((a, b) => a.week_of.localeCompare(b.week_of)).map((c) => ({ ...c, label: shortDate(c.week_of) }));
  if (data.length < 2) return <p className="muted small">The weight chart appears after two weekly check-ins.</p>;
  const ws = data.map((d) => d.weight_kg);
  return (
    <div className="chart-box short">
      <ResponsiveContainer>
        <LineChart data={data} margin={{ top: 8, right: 8, left: -14, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke="#2b252f" />
          <XAxis dataKey="label" stroke="#776f7e" tick={{ fill: '#776f7e', fontSize: 12 }} tickLine={false} axisLine={false} />
          <YAxis domain={[Math.floor(Math.min(...ws) - 1), Math.ceil(Math.max(...ws) + 1)]} stroke="#776f7e" tick={{ fill: '#776f7e', fontSize: 12 }} tickLine={false} axisLine={false} width={44} />
          <Tooltip contentStyle={{ background: '#2f2933', border: '1px solid #342d39', borderRadius: 12 }} labelStyle={{ color: '#f2edf4' }} formatter={(v) => [`${v} kg`, 'Weight']} />
          <Line dataKey="weight_kg" stroke="#cda2e3" strokeWidth={2.5} dot={{ r: 3.5, fill: '#cda2e3' }} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
