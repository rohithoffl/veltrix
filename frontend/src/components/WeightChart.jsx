import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { shortDate } from '../lib/format';
import { useTheme } from '../lib/theme';

export function WeightChart({ checkins }) {
  const { chart } = useTheme();
  const data = [...checkins].sort((a, b) => a.week_of.localeCompare(b.week_of)).map((c) => ({ ...c, label: shortDate(c.week_of) }));
  if (data.length < 2) return <p className="muted small">The weight chart appears after two weekly check-ins.</p>;
  const ws = data.map((d) => d.weight_kg);
  return (
    <div className="chart-box short">
      <ResponsiveContainer>
        <LineChart data={data} margin={{ top: 8, right: 8, left: -14, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke={chart.grid} />
          <XAxis dataKey="label" stroke={chart.axis} tick={{ fill: chart.axis, fontSize: 12 }} tickLine={false} axisLine={false} />
          <YAxis domain={[Math.floor(Math.min(...ws) - 1), Math.ceil(Math.max(...ws) + 1)]} stroke={chart.axis} tick={{ fill: chart.axis, fontSize: 12 }} tickLine={false} axisLine={false} width={44} />
          <Tooltip contentStyle={{ background: 'var(--surface-solid)', border: '1px solid var(--line)', borderRadius: 12, color: 'var(--text)' }} labelStyle={{ color: 'var(--text)' }} formatter={(v) => [`${v} kg`, 'Weight']} />
          <Line dataKey="weight_kg" stroke={chart.a} strokeWidth={2.5} dot={{ r: 3.5, fill: chart.a }} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
