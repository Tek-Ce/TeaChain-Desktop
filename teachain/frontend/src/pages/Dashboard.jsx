import React, { useEffect, useState, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  LineChart, Line, BarChart, Bar, XAxis, YAxis, CartesianGrid,
  Tooltip, Legend, ResponsiveContainer, ReferenceLine,
} from 'recharts';
import { api, formatKES, formatKg } from '../api';
import StatCard from '../components/StatCard';

const PRESETS = [
  { label: 'This Year',  months: 0,  mode: 'year' },
  { label: 'Last 12M',   months: 12, mode: 'rolling' },
  { label: 'Last 6M',    months: 6,  mode: 'rolling' },
  { label: 'All Time',   months: 0,  mode: 'all' },
];

function dateRange(preset) {
  const today = new Date();
  const end = today.toISOString().slice(0, 10);
  if (preset.mode === 'year') return { start: `${today.getFullYear()}-01-01`, end };
  if (preset.mode === 'all')  return { start: '2000-01-01', end };
  const d = new Date(today);
  d.setMonth(d.getMonth() - preset.months);
  return { start: d.toISOString().slice(0, 10), end };
}

function KpiSkeleton() {
  return (
    <div className="bg-white rounded-lg shadow p-4 border-l-4 border-gray-200 animate-pulse">
      <div className="h-3 bg-gray-200 rounded w-24 mb-3" />
      <div className="h-7 bg-gray-200 rounded w-32 mb-2" />
      <div className="h-2.5 bg-gray-100 rounded w-20" />
    </div>
  );
}

function ChartSkeleton({ height = 200 }) {
  return (
    <div
      className="animate-pulse bg-gray-100 rounded-lg w-full flex items-center justify-center text-gray-300 text-sm"
      style={{ height }}
    >
      Loading…
    </div>
  );
}

export default function Dashboard() {
  const navigate = useNavigate();
  const today = new Date();

  const [preset, setPreset]       = useState(PRESETS[0]);
  const [dates, setDates]         = useState(dateRange(PRESETS[0]));
  const [factories, setFactories] = useState([]);
  const [fields, setFields]       = useState([]);
  const [factoryId, setFactoryId] = useState('');
  const [fieldId, setFieldId]     = useState('');

  // Data
  const [production, setProduction]     = useState(null);
  const [series, setSeries]             = useState([]);
  const [summary, setSummary]           = useState(null);
  const [bonusSummary, setBonusSummary] = useState(null);
  const [perField, setPerField]         = useState([]);
  const [advisories, setAdvisories]     = useState([]);

  // Per-section loading flags
  const [kpisLoading, setKpisLoading]           = useState(true);
  const [chartsLoading, setChartsLoading]       = useState(true);
  const [advisoriesLoading, setAdvisoriesLoading] = useState(true);

  // Load filter options once
  useEffect(() => {
    api.get('/api/v1/factories/').then(r => setFactories(r?.data || []));
    api.get('/api/v1/fields/').then(r => setFields(r?.data || []));
  }, []);

  const load = useCallback(() => {
    setKpisLoading(true);
    setChartsLoading(true);
    setAdvisoriesLoading(true);

    const { start, end } = dates;
    const fq   = factoryId ? `&factory_id=${factoryId}` : '';
    const fldq = fieldId   ? `&field_id=${fieldId}`     : '';

    // KPI cards — production + summary + bonus fire together, render as soon as all three resolve
    Promise.all([
      api.get(`/api/v1/deliveries/dashboard/production?start_date=${start}&end_date=${end}${fq}`),
      api.get(`/api/v1/profitability/monthly?start_date=${start}&end_date=${end}${fq}${fldq}`),
      api.get(`/api/v1/bonus/summary?start_date=${start}&end_date=${end}`),
    ]).then(([prod, sum_, bonus]) => {
      setProduction(prod?.data   || null);
      setSummary(sum_?.data      || null);
      setBonusSummary(bonus?.data || null);
      setKpisLoading(false);
    }).catch(() => setKpisLoading(false));

    // Charts — monthly series + per-field
    Promise.all([
      api.get(`/api/v1/profitability/monthly-series?start_date=${start}&end_date=${end}${fq}${fldq}`),
      api.get(`/api/v1/profitability/per-field?start_date=${start}&end_date=${end}${fq}`),
    ]).then(([ser, pf]) => {
      setSeries(ser?.data  || []);
      setPerField(pf?.data || []);
      setChartsLoading(false);
    }).catch(() => setChartsLoading(false));

    // Advisories
    api.get('/api/v1/advisory/active')
      .then(adv => setAdvisories(adv?.data || []))
      .catch(() => {})
      .finally(() => setAdvisoriesLoading(false));
  }, [dates, factoryId, fieldId]);

  useEffect(() => { load(); }, [load]);

  const applyPreset = (p) => { setPreset(p); setDates(dateRange(p)); };

  // KPIs (computed once kpisLoading is false)
  const totalKg        = Number(production?.total_kilos || 0);
  const income         = Number(summary?.total_income_incl_bonus || summary?.total_income || 0);
  const confirmedBonus = Number(bonusSummary?.total_confirmed_bonus || 0);
  const pendingBonus   = Number(bonusSummary?.total_pending_bonus   || 0);
  const costs          = Number(summary?.total_costs || 0);
  const profit         = income - costs;
  const margin         = income > 0 ? ((profit / income) * 100).toFixed(1) : '—';

  // Merge production + series into chart data
  const monthMap = {};
  (production?.monthly || []).forEach(m => {
    monthMap[m.month] = { month: m.month, kg: Number(m.total_kilos || 0) };
  });
  series.forEach(m => {
    if (!monthMap[m.month]) monthMap[m.month] = { month: m.month, kg: 0 };
    monthMap[m.month].income = m.total_income;
    monthMap[m.month].bonus  = m.bonus;
    monthMap[m.month].costs  = m.costs;
    monthMap[m.month].profit = m.profit;
  });
  const chartData = Object.values(monthMap).sort((a, b) => a.month.localeCompare(b.month));

  return (
    <div className="space-y-5">
      {/* Header + filters */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-green-900">Dashboard</h1>
          <p className="text-gray-500 text-sm">Farm overview — click any card to drill down</p>
        </div>
        <div className="flex flex-wrap gap-2 items-end">
          <div className="flex rounded-lg border overflow-hidden text-xs">
            {PRESETS.map(p => (
              <button
                key={p.label}
                onClick={() => applyPreset(p)}
                className={`px-3 py-1.5 transition-colors ${
                  preset?.label === p.label ? 'bg-green-700 text-white' : 'bg-white text-gray-600 hover:bg-gray-50'
                }`}
              >
                {p.label}
              </button>
            ))}
          </div>
          <input type="date" value={dates.start}
            onChange={e => { setPreset(null); setDates(d => ({ ...d, start: e.target.value })); }}
            className="border rounded-lg px-2 py-1.5 text-xs" />
          <span className="text-gray-400 text-xs self-center">to</span>
          <input type="date" value={dates.end}
            onChange={e => { setPreset(null); setDates(d => ({ ...d, end: e.target.value })); }}
            className="border rounded-lg px-2 py-1.5 text-xs" />
          <select value={factoryId} onChange={e => setFactoryId(e.target.value)}
            className="border rounded-lg px-2 py-1.5 text-xs">
            <option value="">All factories</option>
            {factories.map(f => <option key={f.id} value={f.id}>{f.name}</option>)}
          </select>
          <select value={fieldId} onChange={e => setFieldId(e.target.value)}
            className="border rounded-lg px-2 py-1.5 text-xs">
            <option value="">All fields</option>
            {fields.map(f => <option key={f.id} value={f.id}>{f.name}</option>)}
          </select>
        </div>
      </div>

      {/* KPI row — skeletons until kpisLoading resolves */}
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
        {kpisLoading ? (
          Array.from({ length: 5 }).map((_, i) => <KpiSkeleton key={i} />)
        ) : (
          <>
            <div onClick={() => navigate('/deliveries')} className="cursor-pointer">
              <StatCard label="Total Harvest" value={formatKg(totalKg)} sub={`${dates.start} → ${dates.end}`} />
            </div>
            <div onClick={() => navigate('/payments')} className="cursor-pointer">
              <StatCard label="Confirmed Income" value={formatKES(income)} sub="Payments + bonuses" color="blue" />
            </div>
            <div onClick={() => navigate('/payments?tab=bonus')} className="cursor-pointer">
              <StatCard
                label="Auction Bonuses"
                value={formatKES(confirmedBonus)}
                sub={pendingBonus > 0 ? `+ ${formatKES(pendingBonus)} pending` : 'Confirmed'}
                color="amber"
              />
            </div>
            <div onClick={() => navigate('/expenses')} className="cursor-pointer">
              <StatCard label="Total Costs" value={formatKES(costs)} sub="Labour, inputs, pruning" color="amber" />
            </div>
            <div onClick={() => navigate('/profitability')} className="cursor-pointer">
              <StatCard
                label="Net Profit"
                value={formatKES(profit)}
                sub={income > 0 ? `${margin}% margin` : 'No confirmed income'}
                color={profit >= 0 ? 'green' : 'red'}
              />
            </div>
          </>
        )}
      </div>

      {/* Charts — skeletons until chartsLoading resolves */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* Yield trend */}
        <div className="bg-white rounded-xl shadow-sm p-4">
          <div className="flex justify-between items-center mb-3">
            <h2 className="font-semibold text-gray-700 text-sm">Monthly Harvest (KG)</h2>
            <button onClick={() => navigate('/deliveries')}
              className="text-xs text-green-600 hover:underline">View all →</button>
          </div>
          {chartsLoading ? <ChartSkeleton /> : chartData.length === 0 ? (
            <div className="flex items-center justify-center h-44 text-gray-400 text-sm">No delivery data</div>
          ) : (
            <ResponsiveContainer width="100%" height={200}>
              <LineChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                <XAxis dataKey="month" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 10 }} width={50} />
                <Tooltip formatter={(v) => [`${Number(v).toFixed(1)} kg`, 'KG']} />
                <Line type="monotone" dataKey="kg" stroke="#2E7D32" strokeWidth={2} dot={{ r: 2 }} name="KG" />
              </LineChart>
            </ResponsiveContainer>
          )}
        </div>

        {/* Income vs Costs */}
        <div className="bg-white rounded-xl shadow-sm p-4">
          <div className="flex justify-between items-center mb-3">
            <h2 className="font-semibold text-gray-700 text-sm">Income vs Costs (KES)</h2>
            <button onClick={() => navigate('/profitability')}
              className="text-xs text-green-600 hover:underline">Analyse →</button>
          </div>
          {chartsLoading ? <ChartSkeleton /> : series.length === 0 ? (
            <div className="flex items-center justify-center h-44 text-gray-400 text-sm">No financial data</div>
          ) : (
            <ResponsiveContainer width="100%" height={200}>
              <BarChart data={series}>
                <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                <XAxis dataKey="month" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 10 }} width={65}
                  tickFormatter={v => `${(v / 1000).toFixed(0)}k`} />
                <Tooltip formatter={v => formatKES(v)} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="income" fill="#4CAF50" name="Income" stackId="income" />
                <Bar dataKey="bonus"  fill="#F59E0B" name="Bonus"  stackId="income" />
                <Bar dataKey="costs"  fill="#EF9A9A" name="Costs" />
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>

        {/* Profit trend */}
        {!chartsLoading && series.some(m => m.profit !== 0) && (
          <div className="bg-white rounded-xl shadow-sm p-4">
            <div className="flex justify-between items-center mb-3">
              <h2 className="font-semibold text-gray-700 text-sm">Monthly Profit / Loss (KES)</h2>
              <button onClick={() => navigate('/reports')}
                className="text-xs text-green-600 hover:underline">Statistics →</button>
            </div>
            <ResponsiveContainer width="100%" height={200}>
              <BarChart data={series}>
                <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                <XAxis dataKey="month" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 10 }} width={65}
                  tickFormatter={v => `${(v / 1000).toFixed(0)}k`} />
                <ReferenceLine y={0} stroke="#9E9E9E" />
                <Tooltip formatter={v => formatKES(v)} />
                <Bar dataKey="profit" name="Profit" fill="#4CAF50" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}

        {/* Per-field summary */}
        {!chartsLoading && perField.length > 0 && (
          <div className="bg-white rounded-xl shadow-sm p-4">
            <div className="flex justify-between items-center mb-3">
              <h2 className="font-semibold text-gray-700 text-sm">Fields at a Glance</h2>
              <button onClick={() => navigate('/fields')}
                className="text-xs text-green-600 hover:underline">Manage fields →</button>
            </div>
            <table className="w-full text-xs">
              <thead>
                <tr className="text-gray-400 border-b">
                  <th className="text-left py-1.5">Field</th>
                  <th className="text-right py-1.5">KG</th>
                  <th className="text-right py-1.5">Income</th>
                  <th className="text-right py-1.5">Profit</th>
                </tr>
              </thead>
              <tbody>
                {perField.map(f => (
                  <tr key={f.field_id}
                    className="border-b last:border-0 hover:bg-green-50 cursor-pointer"
                    onClick={() => navigate(`/fields/${f.field_id}`)}
                  >
                    <td className="py-1.5 font-medium">{f.field_name}</td>
                    <td className="py-1.5 text-right">{formatKg(f.total_kilos)}</td>
                    <td className="py-1.5 text-right">{formatKES(f.income_attributed)}</td>
                    <td className={`py-1.5 text-right font-semibold ${f.profit >= 0 ? 'text-green-700' : 'text-red-600'}`}>
                      {formatKES(f.profit)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Advisories */}
      {!advisoriesLoading && advisories.length > 0 && (
        <div className="bg-white rounded-xl shadow-sm p-4">
          <h2 className="font-semibold text-gray-700 text-sm mb-3">
            Active Advisories
            <span className="ml-2 bg-amber-100 text-amber-700 text-xs px-2 py-0.5 rounded-full">
              {advisories.length}
            </span>
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {advisories.map((adv, i) => (
              <div key={i} className={`p-3 rounded-lg border-l-4 text-sm ${
                adv.priority === 'high'   ? 'bg-red-50 border-red-500' :
                adv.priority === 'medium' ? 'bg-amber-50 border-amber-500' :
                                            'bg-green-50 border-green-500'
              }`}>
                <p className="font-medium text-gray-800">{adv.title || adv.message}</p>
                {adv.description && <p className="text-gray-500 text-xs mt-1">{adv.description}</p>}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
