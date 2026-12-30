import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { DirectoryStat } from '../types';

const PALETTE = [
  '#6366F1',
  '#22D3EE',
  '#34D399',
  '#F59E0B',
  '#EC4899',
  '#A78BFA',
  '#38BDF8',
  '#FB7185',
  '#4ADE80',
  '#FACC15',
];

const tooltipStyle = {
  backgroundColor: '#0F172A',
  border: '1px solid #334155',
  borderRadius: '8px',
  fontSize: '12px',
  color: '#F1F5F9',
};

export function LanguagePieChart({ data }: { data: Record<string, number> }) {
  const entries = Object.entries(data).slice(0, 10).map(([name, value]) => ({ name, value }));
  if (!entries.length) {
    return <p className="py-12 text-center text-sm text-slate-500">No language data available.</p>;
  }
  return (
    <div className="rm-card p-4">
      <h4 className="mb-3 text-sm font-semibold text-slate-200">
        Language Distribution <span className="text-xs font-normal text-slate-500">(files)</span>
      </h4>
      <div className="h-72">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={entries}
              dataKey="value"
              nameKey="name"
              cx="50%"
              cy="46%"
              innerRadius={58}
              outerRadius={92}
              paddingAngle={2}
              stroke="#0B0F19"
              strokeWidth={2}
            >
              {entries.map((_, i) => (
                <Cell key={i} fill={PALETTE[i % PALETTE.length]} />
              ))}
            </Pie>
            <Tooltip contentStyle={tooltipStyle} />
            <Legend wrapperStyle={{ fontSize: '12px', color: '#CBD5E1' }} />
          </PieChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

export function ExtensionBarChart({ data }: { data: Record<string, number> }) {
  const entries = Object.entries(data).slice(0, 12).map(([ext, count]) => ({ ext, count }));
  if (!entries.length) {
    return <p className="py-12 text-center text-sm text-slate-500">No extension data available.</p>;
  }
  return (
    <div className="rm-card p-4">
      <h4 className="mb-3 text-sm font-semibold text-slate-200">File Counts by Extension</h4>
      <div className="h-72">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={entries} margin={{ top: 8, right: 12, left: -12, bottom: 4 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
            <XAxis dataKey="ext" tick={{ fill: '#94A3B8', fontSize: 11 }} stroke="#334155" />
            <YAxis tick={{ fill: '#94A3B8', fontSize: 11 }} stroke="#334155" allowDecimals={false} />
            <Tooltip contentStyle={tooltipStyle} cursor={{ fill: 'rgba(99,102,241,0.1)' }} />
            <Bar dataKey="count" name="Files" radius={[6, 6, 0, 0]}>
              {entries.map((_, i) => (
                <Cell key={i} fill={i % 2 === 0 ? '#6366F1' : '#22D3EE'} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

export function DirectoryStatsChart({ data }: { data: DirectoryStat[] }) {
  const rows = data.slice(0, 12);
  if (!rows.length) {
    return <p className="py-12 text-center text-sm text-slate-500">No directory stats available.</p>;
  }
  const height = Math.max(240, rows.length * 32 + 60);
  return (
    <div className="rm-card p-4">
      <h4 className="mb-3 text-sm font-semibold text-slate-200">
        Lines of Code by Top-Level Directory
      </h4>
      <div style={{ height }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={rows}
            layout="vertical"
            margin={{ top: 4, right: 20, left: 20, bottom: 4 }}
          >
            <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" horizontal={false} />
            <XAxis type="number" tick={{ fill: '#94A3B8', fontSize: 11 }} stroke="#334155" />
            <YAxis
              type="category"
              dataKey="directory"
              width={110}
              tick={{ fill: '#CBD5E1', fontSize: 11 }}
              stroke="#334155"
            />
            <Tooltip contentStyle={tooltipStyle} cursor={{ fill: 'rgba(99,102,241,0.1)' }} />
            <Bar dataKey="total_lines" name="Lines" fill="#6366F1" radius={[0, 6, 6, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
