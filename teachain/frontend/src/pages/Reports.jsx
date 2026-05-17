import React, { useEffect, useState } from 'react';
import {
  LineChart, Line, BarChart, Bar, AreaChart, Area,
  XAxis, YAxis, CartesianGrid, Tooltip, Legend,
  ResponsiveContainer, PieChart, Pie, Cell, ReferenceLine,
} from 'recharts';
import { api, formatKES, formatKg, formatDate, getToken } from '../api';

const BASE = import.meta.env.VITE_API_URL || 'http://localhost:8001';
const C = ['#1B5E20','#2E7D32','#388E3C','#43A047','#66BB6A','#A5D6A7','#1565C0','#1976D2'];

function csvDownload(path, filename) {
  fetch(`${BASE}${path}`, { headers: { Authorization: `Bearer ${getToken()}` } })
    .then(r => {
      if (!r.ok) { r.text().then(t => alert(`Export failed: ${r.status} ${t.slice(0, 200)}`)); return null; }
      return r.blob();
    })
    .then(blob => {
      if (!blob) return;
      const a = Object.assign(document.createElement('a'),
        { href: URL.createObjectURL(blob), download: filename });
      document.body.appendChild(a); a.click(); document.body.removeChild(a);
      URL.revokeObjectURL(a.href);
    })
    .catch(err => alert(`Export error: ${err.message}`));
}

function exportDataCSV(rows, filename) {
  if (!rows || rows.length === 0) { alert('No data to export'); return; }
  const keys = Object.keys(rows[0]);
  const lines = [keys.join(','), ...rows.map(r => keys.map(k => {
    const v = r[k]; const s = v == null ? '' : String(v);
    return s.includes(',') || s.includes('"') || s.includes('\n') ? `"${s.replace(/"/g,'""')}"` : s;
  }).join(','))];
  const blob = new Blob([lines.join('\n')], { type: 'text/csv' });
  const a = Object.assign(document.createElement('a'), { href: URL.createObjectURL(blob), download: filename });
  document.body.appendChild(a); a.click(); document.body.removeChild(a);
  URL.revokeObjectURL(a.href);
}

// ── Tab groups ───────────────────────────────────────────────────────────────
const GROUPS = [
  {
    label: 'Production',
    tabs: [
      { id: 'harvest',             label: 'Harvest Summary' },
      { id: 'field-performance',   label: 'Field Performance' },
      { id: 'activity',            label: 'Activity & Production' },
      { id: 'statistics',          label: 'Statistics & Trends' },
      { id: 'weather-correlation', label: 'Weather Correlation' },
      { id: 'forecast',            label: 'Forecast' },
    ],
  },
  {
    label: 'Financial',
    tabs: [
      { id: 'income-statement', label: 'Income Statement' },
      { id: 'cash-flow',        label: 'Cash Flow' },
      { id: 'efficiency',       label: 'Efficiency Ratios' },
      { id: 'factory-comparison',label: 'Factory Comparison' },
    ],
  },
  {
    label: 'Credit-Ready',
    tabs: [
      { id: 'credit-summary',    label: 'Farm Summary' },
      { id: 'repayment',         label: 'Repayment Capacity' },
    ],
  },
];

// ── Shared components ────────────────────────────────────────────────────────
function KpiCard({ label, value, sub, color = 'green', signal }) {
  const sig = signal || color;
  const bg = sig === 'red' ? 'bg-red-50' : sig === 'amber' ? 'bg-amber-50' : 'bg-green-50';
  const txt = sig === 'red' ? 'text-red-800' : sig === 'amber' ? 'text-amber-800' : 'text-green-900';
  return (
    <div className={`${bg} rounded-xl p-4`}>
      <p className="text-xs text-gray-500 font-medium">{label}</p>
      <p className={`text-xl font-bold mt-1 ${txt}`}>{value}</p>
      {sub && <p className="text-xs text-gray-400 mt-1">{sub}</p>}
    </div>
  );
}

function RatioRow({ label, value, unit, benchmark, signal }) {
  const dot = signal === 'green' ? 'bg-green-500' : signal === 'red' ? 'bg-red-500' : 'bg-amber-400';
  return (
    <tr className="border-t hover:bg-gray-50">
      <td className="px-4 py-2.5 text-sm">{label}</td>
      <td className="px-4 py-2.5 text-sm text-right font-semibold">{value != null ? `${value}${unit || ''}` : '—'}</td>
      <td className="px-4 py-2.5 text-xs text-gray-400">{benchmark}</td>
      <td className="px-4 py-2.5 text-center">
        <span className={`inline-block w-2.5 h-2.5 rounded-full ${dot}`} />
      </td>
    </tr>
  );
}

function Section({ title, children }) {
  return (
    <div className="bg-white rounded-xl shadow-sm overflow-hidden">
      <div className="px-4 py-3 border-b">
        <h3 className="font-semibold text-gray-700 text-sm">{title}</h3>
      </div>
      <div className="p-4">{children}</div>
    </div>
  );
}

function Empty({ text = 'No data' }) {
  return <div className="flex items-center justify-center h-36 text-gray-400 text-sm">{text}</div>;
}

function nextQuarterStart() {
  const now = new Date();
  const q = Math.floor(now.getMonth() / 3) + 1; // current quarter
  const nextQ = q >= 4 ? 1 : q + 1;
  const yr = q >= 4 ? now.getFullYear() + 1 : now.getFullYear();
  const month = String((nextQ - 1) * 3 + 1).padStart(2, '0');
  return `${yr}-${month}-01`;
}

// ── Scoped export buttons ─────────────────────────────────────────────────────
function ScopedExportButtons({ activeGroup, startDate, endDate, fieldId, factoryId, loanTenure }) {
  const [pdfLoading,  setPdfLoading]  = useState(false);
  const [xlsxLoading, setXlsxLoading] = useState(false);
  const [error, setError] = useState('');

  const fq   = factoryId ? `&factory_id=${factoryId}` : '';
  const fldq = fieldId   ? `&field_id=${fieldId}`     : '';
  const d    = `start_date=${startDate}&end_date=${endDate}`;

  const SCOPE = {
    'Production':  {
      pdf:  `/api/v1/reports/production-report?${d}${fldq}${fq}&format=pdf`,
      xlsx: `/api/v1/reports/production-report?${d}${fldq}${fq}&format=xlsx`,
      label: 'Production',
    },
    'Financial': {
      pdf:  `/api/v1/reports/financial-report?${d}&format=pdf`,
      xlsx: `/api/v1/reports/financial-report?${d}&format=xlsx`,
      label: 'Financial',
    },
    'Credit-Ready': {
      pdf:  `/api/v1/reports/credit-report?lookback_months=12&loan_tenure_months=${loanTenure}&format=pdf`,
      xlsx: `/api/v1/reports/credit-report?lookback_months=12&loan_tenure_months=${loanTenure}&format=xlsx`,
      label: 'Credit',
    },
  };

  const scope = SCOPE[activeGroup];
  if (!scope) return null;

  const download = async (path, filename, setLoading) => {
    setLoading(true); setError('');
    try {
      const res = await fetch(`${BASE}${path}`, {
        headers: { Authorization: `Bearer ${getToken()}` },
      });
      if (!res.ok) {
        const txt = await res.text();
        setError(`Export failed (${res.status}): ${txt.slice(0, 120)}`);
        setLoading(false); return;
      }
      const blob = await res.blob();
      const a = Object.assign(document.createElement('a'),
        { href: URL.createObjectURL(blob), download: filename });
      document.body.appendChild(a); a.click();
      document.body.removeChild(a); URL.revokeObjectURL(a.href);
    } catch (e) {
      setError(`Export error: ${e.message}`);
    }
    setLoading(false);
  };

  const pdfName  = `TeaChain_${scope.label}_${startDate}_${endDate}.pdf`;
  const xlsxName = `TeaChain_${scope.label}_${startDate}_${endDate}.xlsx`;

  return (
    <>
      <button
        onClick={() => download(scope.pdf, pdfName, setPdfLoading)}
        disabled={pdfLoading}
        className="bg-red-700 hover:bg-red-800 disabled:opacity-50 text-white px-4 py-2 rounded-lg text-sm font-medium flex items-center gap-1">
        {pdfLoading ? '⏳ Generating PDF...' : `↓ ${scope.label} PDF`}
      </button>
      <button
        onClick={() => download(scope.xlsx, xlsxName, setXlsxLoading)}
        disabled={xlsxLoading}
        className="bg-emerald-700 hover:bg-emerald-800 disabled:opacity-50 text-white px-4 py-2 rounded-lg text-sm font-medium flex items-center gap-1">
        {xlsxLoading ? '⏳ Generating Excel...' : `↓ ${scope.label} Excel`}
      </button>
      {error && (
        <span className="text-xs text-red-600 self-center max-w-xs truncate" title={error}>{error}</span>
      )}
    </>
  );
}

// ── Main component ───────────────────────────────────────────────────────────
export default function Reports() {
  const today = new Date();
  const [startDate, setStartDate] = useState(`${today.getFullYear()}-01-01`);
  const [endDate,   setEndDate]   = useState(today.toISOString().slice(0, 10));
  const [fields,    setFields]    = useState([]);
  const [factories, setFactories] = useState([]);
  const [fieldId,   setFieldId]   = useState('');
  const [factoryId, setFactoryId] = useState('');
  const [activeGroup, setActiveGroup] = useState('Production');
  const [tab,   setTab]   = useState('harvest');
  const [data,  setData]  = useState(null);
  const [loading, setLoading] = useState(false);
  const [loanTenure, setLoanTenure] = useState(24);

  useEffect(() => {
    api.get('/api/v1/fields/').then(r    => setFields(r?.data    || []));
    api.get('/api/v1/factories/').then(r => setFactories(r?.data || []));
  }, []);

  // Auto-load for no-filter tabs (weather, forecast, credit) on tab switch
  const autoLoadTabs = ['weather-correlation', 'forecast', 'credit-summary', 'repayment'];
  useEffect(() => {
    if (autoLoadTabs.includes(tab)) {
      setData(null);
      // slight delay so state settles before load
      const t = setTimeout(() => load(), 50);
      return () => clearTimeout(t);
    }
  }, [tab]); // eslint-disable-line react-hooks/exhaustive-deps

  const creditTabs = ['credit-summary', 'repayment'];
  const noDateTabs = [...creditTabs, 'activity', 'weather-correlation', 'forecast'];
  const fq   = factoryId ? `&factory_id=${factoryId}` : '';
  const fldq = fieldId   ? `&field_id=${fieldId}`     : '';

  const load = async () => {
    if (tab === 'activity') return; // managed by ActivityPanel itself
    setLoading(true); setData(null);
    const d = `start_date=${startDate}&end_date=${endDate}`;
    const paths = {
      'harvest':           `/api/v1/reports/harvest-summary?${d}${fq}${fldq}`,
      'field-performance': `/api/v1/reports/field-performance?${d}${fldq}`,
      'statistics':        `/api/v1/reports/statistics?${d}${fq}${fldq}`,
      'income-statement':  `/api/v1/reports/income-statement?${d}`,
      'cash-flow':         `/api/v1/reports/cash-flow?${d}`,
      'efficiency':        `/api/v1/reports/efficiency-ratios?${d}`,
      'factory-comparison':`/api/v1/reports/factory-comparison?${d}`,
      'credit-summary':      `/api/v1/reports/credit-summary?lookback_months=12`,
      'repayment':           `/api/v1/reports/repayment-capacity?lookback_months=12&loan_tenure_months=${loanTenure}`,
      'weather-correlation': `/api/v1/reports/weather-overlay?${d}`,
      'forecast':            `/api/v1/forecast/income?quarter=${nextQuarterStart()}`,
    };
    const res = await api.get(paths[tab]);
    setData(res?.data || res || null);
    setLoading(false);
  };

  const showFactory = ['harvest','statistics','factory-comparison'].includes(tab);
  const showField   = ['harvest','statistics','field-performance'].includes(tab);
  const showDates   = !noDateTabs.includes(tab);

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold text-green-900">Reports</h1>
        <p className="text-gray-500 text-sm">Production, financial analysis &amp; credit-ready reports</p>
      </div>

      {/* Group tabs */}
      <div className="flex gap-1 border-b">
        {GROUPS.map(g => (
          <button key={g.label}
            onClick={() => { setActiveGroup(g.label); setTab(g.tabs[0].id); setData(null); }}
            className={`px-5 py-2 text-sm font-semibold transition-colors border-b-2 -mb-px ${
              activeGroup === g.label
                ? 'border-green-700 text-green-800'
                : 'border-transparent text-gray-400 hover:text-gray-700'
            }`}>
            {g.label}
          </button>
        ))}
      </div>

      {/* Sub-tabs */}
      <div className="flex gap-1 flex-wrap">
        {GROUPS.find(g => g.label === activeGroup)?.tabs.map(t => (
          <button key={t.id}
            onClick={() => { setTab(t.id); setData(null); }}
            className={`px-3 py-1.5 rounded-lg text-sm transition-colors ${
              tab === t.id ? 'bg-green-700 text-white' : 'bg-white border text-gray-600 hover:bg-gray-50'
            }`}>
            {t.label}
          </button>
        ))}
      </div>

      {/* Filters */}
      <div className="bg-white rounded-xl shadow-sm p-4 flex flex-wrap gap-3 items-end">
        {showDates && <>
          <div>
            <label className="block text-xs text-gray-500 mb-1">From</label>
            <input type="date" value={startDate} onChange={e => setStartDate(e.target.value)}
              className="border rounded-lg px-3 py-1.5 text-sm" />
          </div>
          <div>
            <label className="block text-xs text-gray-500 mb-1">To</label>
            <input type="date" value={endDate} onChange={e => setEndDate(e.target.value)}
              className="border rounded-lg px-3 py-1.5 text-sm" />
          </div>
        </>}
        {showFactory && (
          <div>
            <label className="block text-xs text-gray-500 mb-1">Factory</label>
            <select value={factoryId} onChange={e => setFactoryId(e.target.value)}
              className="border rounded-lg px-3 py-1.5 text-sm">
              <option value="">All factories</option>
              {factories.map(f => <option key={f.id} value={f.id}>{f.name}</option>)}
            </select>
          </div>
        )}
        {showField && (
          <div>
            <label className="block text-xs text-gray-500 mb-1">Field</label>
            <select value={fieldId} onChange={e => setFieldId(e.target.value)}
              className="border rounded-lg px-3 py-1.5 text-sm">
              <option value="">All fields</option>
              {fields.map(f => <option key={f.id} value={f.id}>{f.name}</option>)}
            </select>
          </div>
        )}
        {tab === 'repayment' && (
          <div>
            <label className="block text-xs text-gray-500 mb-1">Loan tenure (months)</label>
            <input type="number" min={6} max={60} value={loanTenure}
              onChange={e => setLoanTenure(Number(e.target.value))}
              className="border rounded-lg px-3 py-1.5 text-sm w-24" />
          </div>
        )}
        <button onClick={load} disabled={loading}
          className="bg-green-600 hover:bg-green-700 text-white px-5 py-2 rounded-lg text-sm font-medium disabled:opacity-50">
          {loading ? 'Generating...' : 'Generate Report'}
        </button>
        <ScopedExportButtons
          activeGroup={activeGroup}
          startDate={startDate} endDate={endDate}
          fieldId={fieldId} factoryId={factoryId}
          loanTenure={loanTenure}
        />
      </div>

      {loading && <div className="bg-white rounded-xl shadow-sm p-10 text-center text-green-700">Generating report…</div>}

      {/* Self-loading tabs render immediately — no "Generate Report" needed */}
      {tab === 'activity' && (
        <ActivityPanel fieldId={fieldId} fields={fields} />
      )}

      {/* ── REPORT PANELS ────────────────────────────────────────────── */}
      {data && !loading && tab !== 'activity' && (
        <>
          {tab === 'harvest'           && <HarvestPanel          data={data} />}
          {tab === 'field-performance' && <FieldPerformancePanel data={data} />}
          {tab === 'statistics'        && <StatisticsPanel       data={data} />}
          {tab === 'income-statement'  && <IncomeStatementPanel  data={data} />}
          {tab === 'cash-flow'         && <CashFlowPanel         data={data} />}
          {tab === 'efficiency'        && <EfficiencyPanel       data={data} />}
          {tab === 'factory-comparison'&& <FactoryComparisonPanel data={data} />}
          {tab === 'credit-summary'      && <CreditSummaryPanel       data={data} />}
          {tab === 'repayment'           && <RepaymentPanel           data={data} />}
          {tab === 'weather-correlation' && <WeatherCorrelationPanel  data={data} />}
          {tab === 'forecast'            && <ForecastPanel            data={data} fields={fields} />}
        </>
      )}

      {!data && !loading && tab !== 'activity' && (
        <div className="bg-white rounded-xl shadow-sm p-14 text-center text-gray-400 text-sm">
          Set your filters and click <strong>Generate Report</strong>
        </div>
      )}
    </div>
  );
}

// ══════════════════════════════════════════════════════════════════════════════
// PRODUCTION PANELS
// ══════════════════════════════════════════════════════════════════════════════

function HarvestPanel({ data }) {
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <KpiCard label="Total Harvest" value={formatKg(data.total_kg || data.total_kilos)} />
        <KpiCard label="Deliveries" value={data.delivery_count || '—'} />
        <KpiCard label="Avg / Day" value={data.avg_daily_kg ? formatKg(data.avg_daily_kg) : '—'} />
        <KpiCard label="Peak Day" value={data.peak_day || '—'} />
      </div>
      {data.monthly_series?.length > 0 && (
        <Section title="Monthly Harvest Trend">
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={data.monthly_series}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
              <XAxis dataKey="month" tick={{ fontSize: 10 }} />
              <YAxis tick={{ fontSize: 10 }} />
              <Tooltip formatter={v => [`${Number(v).toFixed(1)} kg`]} />
              <Bar dataKey="kg" fill="#2E7D32" name="KG" />
            </BarChart>
          </ResponsiveContainer>
        </Section>
      )}
      {data.per_field?.length > 0 && (
        <Section title="Per-Field Breakdown">
          <table className="w-full text-sm">
            <thead className="bg-green-50 text-green-900">
              <tr>
                <th className="text-left px-4 py-2">Field</th>
                <th className="text-right px-4 py-2">Total KG</th>
                <th className="text-right px-4 py-2">KG / acre</th>
              </tr>
            </thead>
            <tbody>
              {data.per_field.map(f => (
                <tr key={f.field_id} className="border-t hover:bg-gray-50">
                  <td className="px-4 py-2">{f.field_name}</td>
                  <td className="px-4 py-2 text-right">{formatKg(f.total_kg || f.total_kilos)}</td>
                  <td className="px-4 py-2 text-right">{f.yield_per_acre ? formatKg(f.yield_per_acre) : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Section>
      )}
    </div>
  );
}

function FieldPerformancePanel({ data }) {
  const fields = data?.fields || [];
  return (
    <div className="space-y-4">
      <Section title="Field Yield Ranking">
        <table className="w-full text-sm">
          <thead className="bg-green-50 text-green-900">
            <tr>
              <th className="text-center px-3 py-2">#</th>
              <th className="text-left px-3 py-2">Field</th>
              <th className="text-right px-3 py-2">Acres</th>
              <th className="text-right px-3 py-2">Total KG</th>
              <th className="text-right px-3 py-2">KG / Acre</th>
              <th className="text-left px-3 py-2">Trend</th>
              <th className="text-right px-3 py-2">Input kg/ac</th>
              <th className="text-right px-3 py-2">Activity gap</th>
            </tr>
          </thead>
          <tbody>
            {fields.map(f => (
              <tr key={f.field_id} className="border-t hover:bg-gray-50">
                <td className="px-3 py-2 text-center text-gray-400">{f.rank}</td>
                <td className="px-3 py-2 font-medium">
                  {f.field_name}
                  {f.is_rented && <span className="ml-2 text-xs bg-blue-100 text-blue-700 px-1.5 py-0.5 rounded">rented</span>}
                </td>
                <td className="px-3 py-2 text-right">{f.acreage}</td>
                <td className="px-3 py-2 text-right">{formatKg(f.total_kilos)}</td>
                <td className="px-3 py-2 text-right font-semibold">{formatKg(f.yield_per_acre)}</td>
                <td className="px-3 py-2">
                  <span className={`text-xs px-2 py-0.5 rounded-full ${
                    f.trend_direction === 'improving' ? 'bg-green-100 text-green-700' :
                    f.trend_direction === 'declining' ? 'bg-red-100 text-red-700' :
                    'bg-gray-100 text-gray-600'
                  }`}>
                    {f.trend_direction === 'improving' ? '↑' : f.trend_direction === 'declining' ? '↓' : '→'} {f.trend_direction}
                  </span>
                </td>
                <td className="px-3 py-2 text-right">{f.input_intensity_kg_per_acre ?? '—'}</td>
                <td className="px-3 py-2 text-right text-xs text-gray-400">
                  {f.activity_gap_days != null ? `${f.activity_gap_days}d ago` : '—'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Section>
      {fields.map(f => f.monthly_series?.length > 2 && (
        <Section key={f.field_id} title={`${f.field_name} — Monthly Yield`}>
          <ResponsiveContainer width="100%" height={160}>
            <AreaChart data={f.monthly_series}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
              <XAxis dataKey="month" tick={{ fontSize: 9 }} />
              <YAxis tick={{ fontSize: 9 }} />
              <Tooltip formatter={v => [`${Number(v).toFixed(1)} kg`]} />
              <Area type="monotone" dataKey="kilos" fill="#C8E6C9" stroke="#2E7D32" strokeWidth={2} name="KG" />
            </AreaChart>
          </ResponsiveContainer>
        </Section>
      ))}
    </div>
  );
}

// ── Rainfall badge ────────────────────────────────────────────────────────────
function RainBadge({ mm, context }) {
  const ctx = context || (mm == null ? 'unknown' : mm > 15 ? 'adequate' : mm >= 5 ? 'moderate' : 'dry');
  const cls = ctx === 'adequate' ? 'bg-blue-100 text-blue-700'
            : ctx === 'moderate' ? 'bg-yellow-100 text-yellow-700'
            : ctx === 'dry'      ? 'bg-red-100 text-red-600'
            :                      'bg-gray-100 text-gray-500';
  return (
    <span className={`inline-block text-xs px-2 py-0.5 rounded-full font-medium ${cls}`}>
      {mm != null ? `${Number(mm).toFixed(0)} mm` : '?'} · {ctx}
    </span>
  );
}

// ── Fertilizer Analysis Section ───────────────────────────────────────────────
function FertilizerAnalysisView({ data }) {
  const [curveIdx, setCurveIdx] = useState(0);
  if (!data) return null;
  const { summary, application_to_application_curves: curves, type_comparison, weather_interaction } = data;
  const totalApps = summary?.total_applications || 0;

  if (totalApps === 0) return (
    <Section title="Fertilizer Analysis">
      <Empty text={type_comparison?.insight || 'No fertilizer data for this field in the selected period.'} />
    </Section>
  );

  const selCurve = curves?.[curveIdx];

  return (
    <div className="space-y-4">
      {/* KPIs */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <KpiCard label="Total Applications"  value={totalApps} />
        <KpiCard label="Avg Yield Gain"      value={`+${summary.avg_kg_gain_per_application} kg/ac`}
          signal={summary.avg_kg_gain_per_application > 0 ? 'green' : 'amber'} />
        <KpiCard label="Best Type"           value={summary.best_performing_type || '—'} />
        <KpiCard label="Best Month"          value={summary.best_performing_month || '—'} />
      </div>

      {/* Application-to-application curves */}
      {curves?.length > 0 && (
        <Section title="Fertilizer Response Curves — Application to Next Application">
          {/* Selector */}
          <div className="flex gap-2 flex-wrap mb-4">
            {curves.map((c, i) => (
              <button key={i} onClick={() => setCurveIdx(i)}
                className={`text-xs px-3 py-1 rounded-full border ${i === curveIdx ? 'bg-green-700 text-white border-green-700' : 'text-gray-600 border-gray-300 hover:bg-gray-50'}`}>
                {c.application_date?.slice(0, 7)} · {c.fertilizer_type?.split(' ')[0]}
              </button>
            ))}
          </div>
          {selCurve && (
            <>
              <div className="flex flex-wrap gap-3 mb-3 text-xs text-gray-500">
                <span><strong>{selCurve.fertilizer_type}</strong> · {selCurve.quantity_kg?.toFixed(1)} kg applied</span>
                {selCurve.n_per_acre && <span>{selCurve.n_per_acre.toFixed(1)} kg N/ac</span>}
                <RainBadge mm={selCurve.rainfall_7d_after_mm} context={selCurve.rainfall_context} />
                <span>Baseline: {selCurve.pre_yield_kg_per_acre} kg/ac</span>
                <span className={selCurve.peak_effect_kg > 0 ? 'text-green-700 font-medium' : 'text-red-600'}>
                  Peak gain: {selCurve.peak_effect_kg >= 0 ? '+' : ''}{selCurve.peak_effect_kg} kg/ac (wk {selCurve.weeks_to_peak})
                </span>
              </div>
              {selCurve.weekly_yield_curve?.length > 0 ? (
                <ResponsiveContainer width="100%" height={220}>
                  <LineChart data={selCurve.weekly_yield_curve}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                    <XAxis dataKey="week" label={{ value: 'Week', position: 'insideBottom', fontSize: 10, dy: 6 }} tick={{ fontSize: 9 }} />
                    <YAxis tick={{ fontSize: 9 }} label={{ value: 'kg/ac', angle: -90, position: 'insideLeft', fontSize: 10 }} />
                    <Tooltip formatter={v => [`${Number(v).toFixed(2)} kg/ac`]} labelFormatter={w => `Week ${w}`} />
                    <ReferenceLine y={selCurve.pre_yield_kg_per_acre} stroke="#9E9E9E" strokeDasharray="4 3"
                      label={{ value: 'Baseline', fontSize: 9, fill: '#9E9E9E' }} />
                    <Line type="monotone" dataKey="kg_per_acre" stroke="#2E7D32" strokeWidth={2.5} dot={{ r: 3 }} name="kg/acre" />
                  </LineChart>
                </ResponsiveContainer>
              ) : <Empty text="No delivery data in this window — curve unavailable." />}
            </>
          )}
        </Section>
      )}

      {/* Application summary table */}
      <Section title="Applications — Summary Table">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-green-50"><tr>
              <th className="text-left px-3 py-2">Date</th>
              <th className="text-left px-3 py-2">Type</th>
              <th className="text-right px-3 py-2">Qty (kg)</th>
              <th className="text-right px-3 py-2">N/ac</th>
              <th className="text-right px-3 py-2">Baseline kg/ac</th>
              <th className="text-right px-3 py-2">Peak gain</th>
              <th className="text-right px-3 py-2">Wks to peak</th>
              <th className="text-left px-3 py-2">Rainfall</th>
            </tr></thead>
            <tbody>
              {curves?.map((c, i) => (
                <tr key={i} className={`border-t hover:bg-gray-50 ${i === curveIdx ? 'bg-green-50' : ''}`}
                  onClick={() => setCurveIdx(i)} style={{ cursor: 'pointer' }}>
                  <td className="px-3 py-2 text-xs">{c.application_date}</td>
                  <td className="px-3 py-2 font-medium text-xs">{c.fertilizer_type}</td>
                  <td className="px-3 py-2 text-right text-xs">{c.quantity_kg?.toFixed(1)}</td>
                  <td className="px-3 py-2 text-right text-xs">{c.n_per_acre?.toFixed(1) ?? '—'}</td>
                  <td className="px-3 py-2 text-right text-xs">{c.pre_yield_kg_per_acre?.toFixed(1)}</td>
                  <td className={`px-3 py-2 text-right text-xs font-semibold ${c.peak_effect_kg > 0 ? 'text-green-700' : c.peak_effect_kg < 0 ? 'text-red-600' : 'text-gray-400'}`}>
                    {c.peak_effect_kg >= 0 ? '+' : ''}{c.peak_effect_kg?.toFixed(1)} kg/ac
                  </td>
                  <td className="px-3 py-2 text-right text-xs">{c.weeks_to_peak}</td>
                  <td className="px-3 py-2"><RainBadge mm={c.rainfall_7d_after_mm} context={c.rainfall_context} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Section>

      {/* Type comparison */}
      {type_comparison?.types?.length > 0 && (
        <Section title="Fertilizer Type Comparison">
          <table className="w-full text-sm mb-3">
            <thead className="bg-green-50"><tr>
              <th className="text-left px-3 py-2">Type</th>
              <th className="text-right px-3 py-2">Events</th>
              <th className="text-right px-3 py-2">Avg gain kg/ac</th>
              <th className="text-right px-3 py-2">kg gain / kg N</th>
              <th className="text-right px-3 py-2">Avg rain 7d</th>
              <th className="text-left px-3 py-2">Best month</th>
            </tr></thead>
            <tbody>
              {type_comparison.types.map((t, i) => (
                <tr key={i} className={`border-t hover:bg-gray-50 ${i === 0 ? 'font-semibold' : ''}`}>
                  <td className="px-3 py-2">{t.fertilizer_type}</td>
                  <td className="px-3 py-2 text-right">{t.event_count}</td>
                  <td className={`px-3 py-2 text-right ${t.avg_kg_gain_per_acre > 0 ? 'text-green-700' : 'text-red-600'}`}>
                    {t.avg_kg_gain_per_acre >= 0 ? '+' : ''}{t.avg_kg_gain_per_acre}
                  </td>
                  <td className="px-3 py-2 text-right">{t.efficiency_kg_per_kg_n ?? '—'}</td>
                  <td className="px-3 py-2 text-right">{t.avg_rainfall_at_application != null ? `${t.avg_rainfall_at_application} mm` : '—'}</td>
                  <td className="px-3 py-2">{t.best_month ?? '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {type_comparison.insight && (
            <p className="text-xs text-gray-600 bg-green-50 rounded p-3">{type_comparison.insight}</p>
          )}
        </Section>
      )}

      {/* Weather interaction */}
      {weather_interaction && (
        <div className="bg-blue-50 border border-blue-200 rounded-xl p-4">
          <p className="font-semibold text-blue-900 text-sm mb-2">Rainfall × Fertilizer Interaction</p>
          <div className="grid grid-cols-2 gap-4 mb-2">
            <div className="bg-white rounded-lg p-3 text-xs">
              <p className="text-gray-500 mb-1">With adequate rainfall ({weather_interaction.applications_with_adequate_rain.count} apps)</p>
              <p className="text-green-700 font-bold text-base">+{weather_interaction.applications_with_adequate_rain.avg_kg_gain} kg/ac avg</p>
              <p className="text-gray-400">{weather_interaction.applications_with_adequate_rain.avg_rainfall_7d} mm avg in 7d</p>
            </div>
            <div className="bg-white rounded-lg p-3 text-xs">
              <p className="text-gray-500 mb-1">Dry conditions ({weather_interaction.applications_with_dry_conditions.count} apps)</p>
              <p className="text-amber-700 font-bold text-base">+{weather_interaction.applications_with_dry_conditions.avg_kg_gain} kg/ac avg</p>
              <p className="text-gray-400">{weather_interaction.applications_with_dry_conditions.avg_rainfall_7d} mm avg in 7d</p>
            </div>
          </div>
          <p className="text-blue-800 text-xs">{weather_interaction.insight}</p>
        </div>
      )}
    </div>
  );
}

// ── Pruning Analysis Section ──────────────────────────────────────────────────
function PruningAnalysisView({ data }) {
  const [cycleIdx, setCycleIdx] = useState(0);
  if (!data) return null;
  const { summary, pruning_cycles, pruning_frequency_analysis } = data;
  if (!pruning_cycles?.length) return (
    <Section title="Pruning Analysis">
      <Empty text="No pruning records found for this field." />
    </Section>
  );

  const sel = pruning_cycles[cycleIdx];
  const recoveryCurve = sel?.monthly_recovery_curve || [];

  return (
    <div className="space-y-4">
      {/* KPIs */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <KpiCard label="Pruning Events" value={summary.total_pruning_events} />
        <KpiCard label="Avg Months to 90% Recovery"
          value={summary.avg_months_to_recovery ? `${summary.avg_months_to_recovery} mo` : '—'} />
        <KpiCard label="Avg KG Lost per Cycle"
          value={summary.avg_cumulative_kg_lost ? formatKg(summary.avg_cumulative_kg_lost) : '—'} signal="amber" />
        <KpiCard label="Currently in Recovery"
          value={summary.field_currently_in_recovery ? 'Yes' : 'No'}
          signal={summary.field_currently_in_recovery ? 'amber' : 'green'} />
      </div>

      {/* Cycle selector */}
      {pruning_cycles.length > 1 && (
        <div className="flex gap-2 flex-wrap">
          {pruning_cycles.map((c, i) => (
            <button key={i} onClick={() => setCycleIdx(i)}
              className={`text-xs px-3 py-1 rounded-full border ${i === cycleIdx ? 'bg-amber-600 text-white border-amber-600' : 'text-gray-600 border-gray-300 hover:bg-gray-50'}`}>
              {c.prune_date}
            </button>
          ))}
        </div>
      )}

      {sel && (
        <>
          {/* Recovery curve with rainfall overlay */}
          <Section title={`Recovery Curve — Pruned ${sel.prune_date}`}>
            <div className="flex flex-wrap gap-4 text-xs text-gray-500 mb-3">
              {sel.prune_start_date && <span>Pruning: {sel.prune_start_date} → {sel.prune_end_date}</span>}
              {sel.zero_yield_weeks != null && <span>Zero-yield: {sel.zero_yield_weeks} weeks</span>}
              {sel.months_to_90pct_recovery != null && <span>90% recovery: {sel.months_to_90pct_recovery} months</span>}
              {sel.cumulative_kg_lost != null && <span className="text-amber-700">KG lost: {formatKg(sel.cumulative_kg_lost)}</span>}
            </div>
            {recoveryCurve.length > 0 ? (
              <ResponsiveContainer width="100%" height={260}>
                <LineChart data={recoveryCurve.map((pt, i) => ({ ...pt, month_num: i + 1 }))}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                  <XAxis dataKey="month_num" label={{ value: 'Month after pruning', position: 'insideBottom', fontSize: 10, dy: 6 }} tick={{ fontSize: 9 }} />
                  <YAxis yAxisId="kg" tick={{ fontSize: 9 }} label={{ value: 'kg/ac', angle: -90, position: 'insideLeft', fontSize: 10 }} />
                  <YAxis yAxisId="mm" orientation="right" tick={{ fontSize: 9 }} tickFormatter={v => `${v}mm`} />
                  <Tooltip formatter={(v, n) => n === 'Rainfall (mm)' ? [`${Number(v).toFixed(0)} mm`] : [`${Number(v).toFixed(1)} kg/ac`]} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <ReferenceLine yAxisId="kg" y={sel.pre_pruning_baseline_kg_per_acre} stroke="#9E9E9E" strokeDasharray="4 3"
                    label={{ value: 'Pre-prune baseline', fontSize: 8, fill: '#9E9E9E' }} />
                  <Line yAxisId="kg" type="monotone" dataKey="actual_kg_per_acre" stroke="#1B5E20" strokeWidth={2.5} dot={{ r: 3 }} name="Yield recovery (kg/ac)" />
                  <Line yAxisId="mm" type="monotone" dataKey="rainfall_mm" stroke="#1565C0" strokeWidth={1.5} dot={false} strokeDasharray="5 3" name="Rainfall (mm)" />
                </LineChart>
              </ResponsiveContainer>
            ) : <Empty text="No delivery data after pruning — recovery data not yet available." />}

            {/* Monthly table */}
            {recoveryCurve.length > 0 && (
              <div className="overflow-x-auto mt-3">
                <table className="w-full text-xs">
                  <thead className="bg-amber-50"><tr>
                    <th className="text-left px-2 py-1">Month</th>
                    <th className="text-right px-2 py-1">kg/ac</th>
                    <th className="text-right px-2 py-1">% Baseline</th>
                    <th className="text-right px-2 py-1">Rainfall</th>
                    <th className="text-right px-2 py-1">vs Avg</th>
                    <th className="text-right px-2 py-1">KG lost (cum.)</th>
                  </tr></thead>
                  <tbody>
                    {recoveryCurve.map((pt, i) => (
                      <tr key={i} className="border-t">
                        <td className="px-2 py-1">{pt.month}</td>
                        <td className="px-2 py-1 text-right font-medium">{pt.actual_kg_per_acre?.toFixed(1)}</td>
                        <td className={`px-2 py-1 text-right ${(pt.recovery_pct || 0) >= 90 ? 'text-green-700' : (pt.recovery_pct || 0) >= 50 ? 'text-amber-600' : 'text-red-500'}`}>
                          {pt.recovery_pct != null ? `${pt.recovery_pct}%` : '—'}
                        </td>
                        <td className="px-2 py-1 text-right">{pt.rainfall_mm != null ? `${pt.rainfall_mm} mm` : '—'}</td>
                        <td className={`px-2 py-1 text-right ${(pt.rainfall_vs_avg_pct || 0) > 0 ? 'text-blue-600' : 'text-amber-600'}`}>
                          {pt.rainfall_vs_avg_pct != null ? `${pt.rainfall_vs_avg_pct > 0 ? '+' : ''}${pt.rainfall_vs_avg_pct}%` : '—'}
                        </td>
                        <td className="px-2 py-1 text-right text-gray-500">{pt.cumulative_kg_lost != null ? formatKg(pt.cumulative_kg_lost) : '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Section>

          {/* Weather during recovery */}
          {sel.weather_during_recovery?.insight && (
            <div className="bg-blue-50 border border-blue-200 rounded-xl p-4 text-sm">
              <p className="font-semibold text-blue-900 mb-1">Rainfall Context</p>
              <p className="text-blue-800 text-xs">{sel.weather_during_recovery.insight}</p>
              {sel.weather_during_recovery.total_rainfall_mm != null && (
                <p className="text-xs text-blue-600 mt-1">
                  Total recovery rainfall: {sel.weather_during_recovery.total_rainfall_mm} mm
                  (hist avg: {sel.weather_during_recovery.hist_avg_rainfall_mm} mm)
                </p>
              )}
            </div>
          )}

          {/* Comparison to previous cycle */}
          {sel.comparison_to_previous_pruning && (
            <div className="bg-green-50 border border-green-200 rounded-xl p-4 text-sm">
              <p className="font-semibold text-green-900 mb-1">vs Previous Pruning ({sel.comparison_to_previous_pruning.previous_pruning_date})</p>
              <div className="grid grid-cols-2 gap-3 mt-2 text-xs">
                <div>
                  <p className="text-gray-500">This pruning season</p>
                  <p className="font-medium">{sel.comparison_to_previous_pruning.current_season}</p>
                  {sel.months_to_90pct_recovery && <p className="text-green-700">{sel.months_to_90pct_recovery} months to 90% recovery</p>}
                </div>
                <div>
                  <p className="text-gray-500">Previous pruning season</p>
                  <p className="font-medium">{sel.comparison_to_previous_pruning.previous_season}</p>
                  {sel.comparison_to_previous_pruning.previous_months_to_recovery && (
                    <p className="text-gray-600">{sel.comparison_to_previous_pruning.previous_months_to_recovery} months to 90% recovery</p>
                  )}
                </div>
              </div>
              <p className="text-green-800 text-xs mt-2 font-medium">{sel.comparison_to_previous_pruning.insight}</p>
            </div>
          )}
        </>
      )}

      {/* Frequency analysis */}
      {pruning_frequency_analysis && (
        <Section title="Pruning Frequency Analysis">
          {pruning_frequency_analysis.avg_cycle_length_months && (
            <p className="text-sm text-gray-700 mb-2">
              Average cycle: <strong>{pruning_frequency_analysis.avg_cycle_length_months} months</strong>
            </p>
          )}
          {pruning_frequency_analysis.recommendation && (
            <p className="text-xs text-gray-600 bg-amber-50 rounded p-3 mb-3">{pruning_frequency_analysis.recommendation}</p>
          )}
          {pruning_frequency_analysis.field_urgency && (
            <div className={`rounded-lg p-3 text-sm flex items-center gap-3 ${
              pruning_frequency_analysis.field_urgency.urgency === 'plan_soon'
                ? 'bg-red-50 border border-red-200' : 'bg-amber-50 border border-amber-200'
            }`}>
              <span className={`text-lg ${pruning_frequency_analysis.field_urgency.urgency === 'plan_soon' ? 'text-red-600' : 'text-amber-600'}`}>
                {pruning_frequency_analysis.field_urgency.urgency === 'plan_soon' ? '⚠' : '📋'}
              </span>
              <div>
                <p className="font-medium text-xs">
                  {pruning_frequency_analysis.field_urgency.months_since_prune} months since last prune
                  {pruning_frequency_analysis.field_urgency.yield_vs_peak_pct != null &&
                    ` · Yield at ${pruning_frequency_analysis.field_urgency.yield_vs_peak_pct}% of post-prune peak`}
                </p>
                <p className="text-xs text-gray-500">
                  {pruning_frequency_analysis.field_urgency.urgency === 'plan_soon'
                    ? 'Plan pruning soon — your cycle is overdue.' : 'Monitor — approaching pruning window.'}
                </p>
              </div>
            </div>
          )}
        </Section>
      )}
    </div>
  );
}

// ── Activity Panel (top-level, self-loading) ──────────────────────────────────
function ActivityPanel({ fieldId, fields }) {
  const today = new Date();
  const [selField,    setSelField]    = useState(fieldId || '');
  const [startDate,   setStartDate]   = useState(`${today.getFullYear() - 1}-01-01`);
  const [endDate,     setEndDate]     = useState(today.toISOString().slice(0, 10));
  const [fertData,    setFertData]    = useState(null);
  const [pruningData, setPruningData] = useState(null);
  const [loading,     setLoading]     = useState(false);
  const [activeView,  setActiveView]  = useState('fertilizer');

  const fetchAll = async (fid) => {
    if (!fid) return;
    setLoading(true); setFertData(null); setPruningData(null);
    const [fr, pr] = await Promise.all([
      api.get(`/api/v1/reports/fertilizer-analysis?field_id=${fid}&start_date=${startDate}&end_date=${endDate}`),
      api.get(`/api/v1/reports/pruning-analysis?field_id=${fid}`),
    ]);
    setFertData(fr?.data || null);
    setPruningData(pr?.data || null);
    setLoading(false);
  };

  useEffect(() => {
    const fid = fieldId || selField;
    if (fid) { setSelField(fid); fetchAll(fid); }
  }, [fieldId]); // eslint-disable-line react-hooks/exhaustive-deps

  const handleSelect = (fid) => { setSelField(fid); fetchAll(fid); };

  return (
    <div className="space-y-4">
      {/* Controls */}
      <div className="bg-white rounded-xl shadow-sm p-4 flex flex-wrap gap-3 items-end">
        <div>
          <label className="block text-xs text-gray-500 mb-1">Field</label>
          <select value={selField} onChange={e => handleSelect(e.target.value)}
            className="border rounded-lg px-3 py-1.5 text-sm">
            <option value="">— choose a field —</option>
            {(fields || []).map(f => <option key={f.id} value={f.id}>{f.name}{f.is_rented ? ' (rented)' : ''}</option>)}
          </select>
        </div>
        <div>
          <label className="block text-xs text-gray-500 mb-1">From</label>
          <input type="date" value={startDate} onChange={e => setStartDate(e.target.value)}
            className="border rounded-lg px-3 py-1.5 text-sm" />
        </div>
        <div>
          <label className="block text-xs text-gray-500 mb-1">To</label>
          <input type="date" value={endDate} onChange={e => setEndDate(e.target.value)}
            className="border rounded-lg px-3 py-1.5 text-sm" />
        </div>
        {selField && (
          <button onClick={() => fetchAll(selField)} disabled={loading}
            className="bg-green-600 hover:bg-green-700 disabled:opacity-50 text-white px-4 py-1.5 rounded-lg text-sm">
            {loading ? 'Loading…' : 'Analyse'}
          </button>
        )}
        {!selField && <p className="text-sm text-gray-400 self-center">Select a field to see activity-production analysis.</p>}
      </div>

      {selField && !loading && (fertData || pruningData) && (
        <>
          {/* View tabs */}
          <div className="flex gap-2">
            {[['fertilizer', 'Fertilizer Analysis'], ['pruning', 'Pruning Cycles']].map(([v, label]) => (
              <button key={v} onClick={() => setActiveView(v)}
                className={`px-4 py-1.5 rounded-lg text-sm font-medium ${activeView === v ? 'bg-green-700 text-white' : 'bg-white border text-gray-600 hover:bg-gray-50'}`}>
                {label}
              </button>
            ))}
          </div>
          {activeView === 'fertilizer' && <FertilizerAnalysisView data={fertData} />}
          {activeView === 'pruning'    && <PruningAnalysisView    data={pruningData} />}
        </>
      )}

      {loading && <div className="bg-white rounded-xl shadow-sm p-10 text-center text-green-700">Analysing activity data…</div>}
    </div>
  );
}

function StatisticsPanel({ data }) {
  const { monthly_yield, income_by_month, yearly_totals, seasonal_avg,
          factory_share, field_share, trend, correlation } = data;
  const incMap = Object.fromEntries((income_by_month || []).map(m => [m.month, m.income]));
  const combined = (monthly_yield || []).map(m => ({ month: m.month, kilos: m.kilos, income: incMap[m.month] || 0 }));

  return (
    <div className="space-y-4">
      {trend && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <KpiCard label="Yield Trend" value={`${trend.direction === 'increasing' ? '↑' : trend.direction === 'decreasing' ? '↓' : '→'} ${trend.direction}`}
            sub={`${trend.slope_kg_per_month > 0 ? '+' : ''}${trend.slope_kg_per_month} kg/month`}
            signal={trend.direction === 'increasing' ? 'green' : 'amber'} />
          <KpiCard label="R² (fit quality)" value={`${(trend.r_squared * 100).toFixed(1)}%`}
            sub={trend.significant ? 'Statistically significant' : 'Not significant'} />
          {correlation?.yield_vs_income && <>
            <KpiCard label="Yield–Income Correlation" value={`r = ${correlation.yield_vs_income.r}`}
              sub={`${correlation.yield_vs_income.strength} correlation`} />
            <KpiCard label="p-value" value={correlation.yield_vs_income.p_value}
              sub={correlation.yield_vs_income.p_value < 0.05 ? '✓ Significant' : 'Not significant'} />
          </>}
        </div>
      )}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {combined.length > 0 && (
          <Section title="Monthly Yield & Income">
            <ResponsiveContainer width="100%" height={210}>
              <LineChart data={combined}>
                <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                <XAxis dataKey="month" tick={{ fontSize: 9 }} />
                <YAxis yAxisId="kg"  orientation="left"  tick={{ fontSize: 9 }} />
                <YAxis yAxisId="inc" orientation="right" tick={{ fontSize: 9 }} tickFormatter={v => `${(v/1000).toFixed(0)}k`} />
                <Tooltip formatter={(v, n) => n === 'KG' ? [`${Number(v).toFixed(1)} kg`] : [formatKES(v)]} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Line yAxisId="kg"  type="monotone" dataKey="kilos"  stroke="#2E7D32" strokeWidth={2} dot={{ r: 2 }} name="KG" />
                <Line yAxisId="inc" type="monotone" dataKey="income" stroke="#1976D2" strokeWidth={2} dot={{ r: 2 }} name="Income" />
              </LineChart>
            </ResponsiveContainer>
          </Section>
        )}
        {seasonal_avg?.length > 0 && (
          <Section title="Seasonal Pattern (avg KG by month)">
            <ResponsiveContainer width="100%" height={210}>
              <BarChart data={seasonal_avg}>
                <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                <XAxis dataKey="month_name" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 10 }} />
                <Tooltip formatter={v => [`${Number(v).toFixed(1)} kg`]} />
                <Bar dataKey="avg_kilos" fill="#43A047" name="Avg KG" />
              </BarChart>
            </ResponsiveContainer>
          </Section>
        )}
        {yearly_totals?.length > 0 && (
          <Section title="Year-over-Year Harvest">
            <ResponsiveContainer width="100%" height={210}>
              <BarChart data={yearly_totals}>
                <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                <XAxis dataKey="year" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 10 }} />
                <Tooltip formatter={v => [`${Number(v).toFixed(0)} kg`]} />
                <Bar dataKey="kilos" fill="#1B5E20" name="Total KG" />
              </BarChart>
            </ResponsiveContainer>
          </Section>
        )}
        {field_share?.length > 0 && (
          <Section title="Field Share">
            <div className="space-y-2 pt-1">
              {field_share.map((f, i) => (
                <div key={f.field}>
                  <div className="flex justify-between text-xs text-gray-600 mb-0.5">
                    <span>{f.field}</span>
                    <span className="font-medium">{formatKg(f.kilos)} ({f.pct}%)</span>
                  </div>
                  <div className="w-full bg-gray-100 rounded-full h-2">
                    <div className="h-2 rounded-full" style={{ width: `${f.pct}%`, background: C[i % C.length] }} />
                  </div>
                </div>
              ))}
            </div>
          </Section>
        )}
      </div>
    </div>
  );
}

// ══════════════════════════════════════════════════════════════════════════════
// FINANCIAL PANELS
// ══════════════════════════════════════════════════════════════════════════════

function IncomeStatementPanel({ data }) {
  const { revenue, expenses, bottom_line, ratios } = data;
  const expEntries = Object.entries(expenses?.by_category || {});

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <KpiCard label="Gross Income" value={formatKES(revenue?.total_gross)} />
        <KpiCard label="Factory Deductions" value={formatKES(revenue?.total_deductions)} sub={`${revenue?.deduction_ratio}% of gross`} signal="amber" />
        <KpiCard label="Net Income" value={formatKES(revenue?.total_net)} signal="green" />
        <KpiCard label="Net Farm Income" value={formatKES(bottom_line?.net_farm_income)}
          signal={bottom_line?.net_farm_income >= 0 ? 'green' : 'red'} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Section title="Revenue by Factory">
          {revenue?.factories?.length > 0 ? (
            <table className="w-full text-sm">
              <thead className="bg-green-50"><tr>
                <th className="text-left px-3 py-2">Factory</th>
                <th className="text-right px-3 py-2">Gross</th>
                <th className="text-right px-3 py-2">Deductions</th>
                <th className="text-right px-3 py-2">Net</th>
                <th className="text-right px-3 py-2">KES/KG</th>
                <th className="text-right px-3 py-2">Ded%</th>
              </tr></thead>
              <tbody>
                {revenue.factories.map(f => (
                  <tr key={f.factory_id} className="border-t hover:bg-gray-50">
                    <td className="px-3 py-2">{f.factory}</td>
                    <td className="px-3 py-2 text-right">{formatKES(f.gross_pay)}</td>
                    <td className="px-3 py-2 text-right text-red-600">{formatKES(f.total_deductions)}</td>
                    <td className="px-3 py-2 text-right font-semibold">{formatKES(f.net_pay)}</td>
                    <td className="px-3 py-2 text-right">{f.net_price_per_kg}</td>
                    <td className="px-3 py-2 text-right">{f.deduction_ratio}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : <Empty />}
        </Section>

        <Section title="Expenses by Category">
          {expEntries.length > 0 ? (
            <>
              <table className="w-full text-sm mb-3">
                <thead className="bg-green-50"><tr>
                  <th className="text-left px-3 py-2">Category</th>
                  <th className="text-right px-3 py-2">Amount</th>
                </tr></thead>
                <tbody>
                  {expEntries.map(([k, v]) => (
                    <tr key={k} className="border-t">
                      <td className="px-3 py-2 capitalize">{k}</td>
                      <td className="px-3 py-2 text-right">{formatKES(v)}</td>
                    </tr>
                  ))}
                  <tr className="border-t font-semibold bg-gray-50">
                    <td className="px-3 py-2">Total</td>
                    <td className="px-3 py-2 text-right">{formatKES(expenses?.total)}</td>
                  </tr>
                </tbody>
              </table>
              <ResponsiveContainer width="100%" height={160}>
                <PieChart>
                  <Pie data={expEntries.map(([k, v]) => ({ name: k, value: v }))}
                    dataKey="value" nameKey="name" cx="50%" cy="50%" outerRadius={60}
                    label={e => `${e.name}: ${((e.value / expenses.total) * 100).toFixed(0)}%`}
                    labelLine={false}>
                    {expEntries.map((_, i) => <Cell key={i} fill={C[i % C.length]} />)}
                  </Pie>
                  <Tooltip formatter={v => [formatKES(v)]} />
                </PieChart>
              </ResponsiveContainer>
            </>
          ) : <Empty />}
        </Section>
      </div>

      <Section title="Key Ratios">
        <table className="w-full text-sm">
          <thead className="bg-green-50"><tr>
            <th className="text-left px-4 py-2">Ratio</th>
            <th className="text-right px-4 py-2">Value</th>
            <th className="text-left px-4 py-2">Benchmark</th>
            <th className="text-center px-4 py-2">Signal</th>
          </tr></thead>
          <tbody>
            {Object.entries(ratios || {}).map(([k, v]) => (
              <RatioRow key={k} label={k.replace(/_/g,' ').replace(/\b\w/g,c=>c.toUpperCase())}
                value={v.value} unit={v.unit} benchmark={v.benchmark} signal={v.signal} />
            ))}
          </tbody>
        </table>
      </Section>

      <div className="grid grid-cols-3 gap-4">
        <KpiCard label="Total KG Delivered" value={formatKg(bottom_line?.total_kilos)} />
        <KpiCard label="Cost per KG" value={`KES ${bottom_line?.cost_per_kg}`} />
        <KpiCard label="Net Price per KG" value={`KES ${bottom_line?.net_price_per_kg}`} />
      </div>
    </div>
  );
}

function CashFlowPanel({ data }) {
  const { monthly, summary, seasonal_pattern } = data;
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <KpiCard label="Total Inflows" value={formatKES(summary?.total_inflows)} signal="green" />
        <KpiCard label="Total Outflows" value={formatKES(summary?.total_outflows)} signal="amber" />
        <KpiCard label="Net Position" value={formatKES(summary?.net_position)}
          signal={summary?.net_position >= 0 ? 'green' : 'red'} />
        <KpiCard label="Avg Monthly Net" value={formatKES(summary?.avg_monthly_net)}
          sub={summary?.tight_months?.length ? `${summary.tight_months.length} deficit months` : 'No deficit months'}
          signal={summary?.avg_monthly_net >= 0 ? 'green' : 'red'} />
      </div>

      {monthly?.length > 0 && (
        <Section title="Monthly Cash Flow">
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={monthly}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
              <XAxis dataKey="month" tick={{ fontSize: 9 }} />
              <YAxis tick={{ fontSize: 9 }} tickFormatter={v => `${(v/1000).toFixed(0)}k`} />
              <ReferenceLine y={0} stroke="#9E9E9E" />
              <Tooltip formatter={v => [formatKES(v)]} />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Bar dataKey="inflows"          fill="#4CAF50" name="Inflows" />
              <Bar dataKey="total_outflows"   fill="#EF9A9A" name="Outflows" />
            </BarChart>
          </ResponsiveContainer>
        </Section>
      )}

      {monthly?.length > 0 && (
        <Section title="Running Balance">
          <ResponsiveContainer width="100%" height={180}>
            <AreaChart data={monthly}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
              <XAxis dataKey="month" tick={{ fontSize: 9 }} />
              <YAxis tick={{ fontSize: 9 }} tickFormatter={v => `${(v/1000).toFixed(0)}k`} />
              <ReferenceLine y={0} stroke="#EF5350" strokeDasharray="4" />
              <Tooltip formatter={v => [formatKES(v), 'Running balance']} />
              <Area type="monotone" dataKey="running_balance" stroke="#1B5E20" fill="#C8E6C9" strokeWidth={2} name="Balance" />
            </AreaChart>
          </ResponsiveContainer>
        </Section>
      )}

      {summary?.tight_months?.length > 0 && (
        <div className="bg-amber-50 border border-amber-200 rounded-xl p-4 text-sm">
          <p className="font-semibold text-amber-800 mb-1">Deficit months</p>
          <p className="text-amber-700">{summary.tight_months.join(', ')}</p>
          <p className="text-amber-600 text-xs mt-1">Plan input purchases or loan repayments away from these months.</p>
        </div>
      )}

      {seasonal_pattern?.length > 0 && (
        <Section title="Seasonal Cash Flow Pattern">
          <ResponsiveContainer width="100%" height={180}>
            <BarChart data={seasonal_pattern}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
              <XAxis dataKey="month_name" tick={{ fontSize: 10 }} />
              <YAxis tick={{ fontSize: 9 }} tickFormatter={v => `${(v/1000).toFixed(0)}k`} />
              <ReferenceLine y={0} stroke="#9E9E9E" />
              <Tooltip formatter={v => [formatKES(v), 'Avg net cash flow']} />
              <Bar dataKey="avg_net_cash_flow" name="Avg Net"
                fill="#2E7D32" />
            </BarChart>
          </ResponsiveContainer>
        </Section>
      )}
    </div>
  );
}

function EfficiencyPanel({ data }) {
  const { ratios, inputs, period } = data;
  const ratioList = Object.entries(ratios || {});

  // Waterfall data for income decomposition
  const waterfallData = inputs ? [
    { name: 'Gross Income',      value: inputs.gross_income,      fill: '#2E7D32' },
    { name: 'Deductions',        value: -inputs.total_deductions, fill: '#EF5350' },
    { name: 'Net Income',        value: inputs.net_income,        fill: '#43A047' },
    { name: 'Labour',            value: -inputs.wage_costs,       fill: '#FF7043' },
    { name: 'Inputs',            value: -inputs.input_costs,      fill: '#FF8A65' },
    { name: 'Pruning',           value: -inputs.pruning_costs,    fill: '#FFA726' },
    { name: 'Other',             value: -inputs.other_costs,      fill: '#FFCC02' },
    { name: 'Net Farm Income',   value: inputs.net_farm_income,   fill: inputs.net_farm_income >= 0 ? '#1B5E20' : '#B71C1C' },
  ] : [];

  return (
    <div className="space-y-4">
      {inputs && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <KpiCard label="Gross Income"     value={formatKES(inputs.gross_income)} />
          <KpiCard label="Total Expenses"   value={formatKES(inputs.total_operating)} signal="amber" />
          <KpiCard label="Net Farm Income"  value={formatKES(inputs.net_farm_income)}
            signal={inputs.net_farm_income >= 0 ? 'green' : 'red'} />
          <KpiCard label="Inventory Value"  value={formatKES(inputs.inventory_value)} />
        </div>
      )}

      {waterfallData.length > 0 && (
        <Section title="Income Decomposition (KES)">
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={waterfallData} margin={{ bottom: 30 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
              <XAxis dataKey="name" tick={{ fontSize: 9 }} angle={-30} textAnchor="end" interval={0} />
              <YAxis tick={{ fontSize: 9 }} tickFormatter={v => `${(v/1000).toFixed(0)}k`} />
              <ReferenceLine y={0} stroke="#9E9E9E" />
              <Tooltip formatter={v => [formatKES(v)]} />
              {waterfallData.map((d, i) => null)}
              <Bar dataKey="value" name="Amount">
                {waterfallData.map((d, i) => <Cell key={i} fill={d.fill} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </Section>
      )}

      <Section title="FFSC Efficiency Ratios">
        <table className="w-full text-sm">
          <thead className="bg-green-50"><tr>
            <th className="text-left px-4 py-2">Ratio</th>
            <th className="text-right px-4 py-2">Value</th>
            <th className="text-left px-4 py-2">Benchmark</th>
            <th className="text-center px-4 py-2">Signal</th>
          </tr></thead>
          <tbody>
            {ratioList.map(([k, v]) => (
              <RatioRow key={k}
                label={k.replace(/_/g,' ').replace(/\b\w/g,c=>c.toUpperCase())}
                value={v.value} unit={v.unit} benchmark={v.benchmark} signal={v.signal} />
            ))}
          </tbody>
        </table>
      </Section>
    </div>
  );
}

function FactoryComparisonPanel({ data }) {
  const { factories, total_kilos } = data;
  if (!factories?.length) return <Empty text="No factory payment data in this period." />;

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {factories.map((f, i) => (
          <div key={f.factory_id} className="bg-white rounded-xl shadow-sm p-4 border-t-4"
            style={{ borderColor: C[i % C.length] }}>
            <p className="font-semibold text-gray-800 text-sm">{f.factory}</p>
            <div className="grid grid-cols-2 gap-2 mt-3 text-xs">
              <div><p className="text-gray-400">Net Price/KG</p><p className="font-bold text-green-800 text-base">KES {f.net_price_per_kg}</p></div>
              <div><p className="text-gray-400">Deduction %</p>
                <p className={`font-bold text-base ${f.deduction_ratio > 25 ? 'text-red-600' : 'text-amber-600'}`}>
                  {f.deduction_ratio}%
                </p>
              </div>
              <div><p className="text-gray-400">Total KG</p><p className="font-medium">{formatKg(f.kilos)}</p></div>
              <div><p className="text-gray-400">Volume share</p><p className="font-medium">{f.volume_share}%</p></div>
              <div><p className="text-gray-400">Gross Pay</p><p className="font-medium">{formatKES(f.total_gross)}</p></div>
              <div><p className="text-gray-400">Net Pay</p><p className="font-medium">{formatKES(f.total_net)}</p></div>
              <div className="col-span-2">
                <p className="text-gray-400">Deduction trend</p>
                <span className={`text-xs px-2 py-0.5 rounded-full ${
                  f.deduction_trend_label === 'improving' ? 'bg-green-100 text-green-700' :
                  f.deduction_trend_label === 'worsening' ? 'bg-red-100 text-red-700' :
                  'bg-gray-100 text-gray-600'
                }`}>{f.deduction_trend_label}</span>
              </div>
            </div>
          </div>
        ))}
      </div>

      <Section title="Net Price per KG — Monthly Trend">
        <ResponsiveContainer width="100%" height={220}>
          <LineChart>
            <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
            <XAxis dataKey="month" type="category" allowDuplicatedCategory={false} tick={{ fontSize: 9 }} />
            <YAxis tick={{ fontSize: 9 }} />
            <Tooltip formatter={v => [`KES ${v}`]} />
            <Legend wrapperStyle={{ fontSize: 11 }} />
            {factories.map((f, i) => (
              <Line key={f.factory_id} data={f.monthly_price_series}
                type="monotone" dataKey="net_price_per_kg"
                stroke={C[i % C.length]} strokeWidth={2} dot={{ r: 2 }} name={f.factory} />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </Section>

      <Section title="Deductions Breakdown">
        <table className="w-full text-sm">
          <thead className="bg-green-50"><tr>
            <th className="text-left px-4 py-2">Factory</th>
            {Object.keys(factories.flatMap(f => Object.keys(f.deduction_breakdown || {}))
              .reduce((a,k) => ({...a,[k]:1}),{})).map(k => (
              <th key={k} className="text-right px-4 py-2 capitalize">{k}</th>
            ))}
            <th className="text-right px-4 py-2">Total Ded.</th>
          </tr></thead>
          <tbody>
            {factories.map(f => {
              const allKeys = Object.keys(factories.flatMap(x => Object.keys(x.deduction_breakdown || {}))
                .reduce((a,k) => ({...a,[k]:1}),{}));
              return (
                <tr key={f.factory_id} className="border-t hover:bg-gray-50">
                  <td className="px-4 py-2 font-medium">{f.factory}</td>
                  {allKeys.map(k => (
                    <td key={k} className="px-4 py-2 text-right text-red-600">
                      {f.deduction_breakdown?.[k] ? formatKES(f.deduction_breakdown[k]) : '—'}
                    </td>
                  ))}
                  <td className="px-4 py-2 text-right font-semibold">{formatKES(f.total_deductions)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </Section>
    </div>
  );
}

// ══════════════════════════════════════════════════════════════════════════════
// CREDIT PANELS
// ══════════════════════════════════════════════════════════════════════════════

function CreditSummaryPanel({ data }) {
  const { farm, income_summary, expense_summary, profitability, stability, assets, scorecard, monthly_income_series } = data;

  const signalDot = (s) => {
    const cls = s === 'green' ? 'bg-green-500' : s === 'red' ? 'bg-red-500' : 'bg-amber-400';
    return <span className={`inline-block w-3 h-3 rounded-full ${cls}`} />;
  };

  const trendPerMonth = stability?.income_trend_per_month ?? 0;
  const trendSignal   = scorecard?.income_trend?.signal || (trendPerMonth >= 0 ? 'green' : 'red');
  const trendDir      = trendPerMonth > 0 ? 'Growing' : trendPerMonth < 0 ? 'Declining' : 'Flat';
  const trendArrow    = trendPerMonth > 0 ? '↑' : trendPerMonth < 0 ? '↓' : '→';
  const trendColor    = trendSignal === 'green' ? 'text-green-300' : 'text-red-300';

  const scorecardRows = [
    { key: 'net_profit_margin',       label: 'Net Profit Margin',          unit: '%',          bench: '> 25% strong' },
    { key: 'operating_expense_ratio', label: 'Operating Expense Ratio',    unit: '%',          bench: '< 60% strong' },
    { key: 'income_stability_cv',     label: 'Income Stability (CV)',      unit: '%',          bench: '< 30% stable' },
    { key: 'production_stability_cv', label: 'Production Stability (CV)',  unit: '%',          bench: '< 25% stable' },
    { key: 'deduction_ratio',         label: 'Deduction Ratio',            unit: '%',          bench: '< 20% normal' },
    { key: 'factory_diversification', label: 'Factory Count',              unit: ' factories', bench: '> 1 reduces risk' },
    { key: 'data_coverage_months',    label: 'Data Coverage',              unit: ' months',    bench: '≥ 12 preferred' },
    { key: 'income_trend',            label: 'Income Trend (KES/month)',   unit: '',           bench: 'Positive = growing' },
  ];

  return (
    <div className="space-y-4">
      <div className="bg-green-900 text-white rounded-xl p-5">
        <h2 className="text-lg font-bold mb-1">Farm Financial Summary</h2>
        <p className="text-green-300 text-sm">{data.period_months}-month period · {data.period?.start} to {data.period?.end}</p>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mt-4 text-center">
          <div><p className="text-green-300 text-xs">Total Acreage</p><p className="text-xl font-bold">{farm?.total_acreage} ac</p></div>
          <div><p className="text-green-300 text-xs">Fields</p><p className="text-xl font-bold">{farm?.num_fields}</p></div>
          <div><p className="text-green-300 text-xs">Factories</p><p className="text-xl font-bold">{farm?.num_factories}</p></div>
          <div><p className="text-green-300 text-xs">Largest Factory Share</p><p className="text-xl font-bold">{farm?.largest_factory_share}%</p></div>
        </div>
        {/* Prominent income trend strip */}
        <div className={`mt-4 pt-4 border-t border-green-700 flex items-center gap-3`}>
          <span className={`text-3xl font-bold ${trendColor}`}>{trendArrow}</span>
          <div>
            <p className={`text-base font-semibold ${trendColor}`}>
              Income Trend: {trendDir} ({trendPerMonth >= 0 ? '+' : ''}{formatKES(trendPerMonth)}/month)
            </p>
            <p className="text-green-400 text-xs">
              {trendPerMonth > 0
                ? 'Farm income is on an upward trajectory — positive indicator for lenders.'
                : trendPerMonth < 0
                ? 'Farm income is declining — lenders will expect explanation or improvement plan.'
                : 'Income trend is flat over the period.'}
            </p>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
        <KpiCard label="Total Net Income"    value={formatKES(income_summary?.total_net)} signal="green" />
        <KpiCard label="Total Expenses"      value={formatKES(expense_summary?.total_expenses)} signal="amber" />
        <KpiCard label="Net Farm Income"     value={formatKES(profitability?.total_net_farm_income)}
          signal={profitability?.total_net_farm_income >= 0 ? 'green' : 'red'} />
        <KpiCard label="Avg Monthly Income"  value={formatKES(income_summary?.avg_monthly_income)} />
        <KpiCard label="Avg Monthly Surplus" value={formatKES(profitability?.avg_monthly_surplus)}
          signal={profitability?.avg_monthly_surplus >= 0 ? 'green' : 'red'} />
        <KpiCard label="Inventory Value"     value={formatKES(assets?.inventory_value)} />
      </div>

      {/* Income trend chart */}
      {monthly_income_series?.length > 0 && (
        <Section title="Monthly Net Income — Trend Analysis">
          <ResponsiveContainer width="100%" height={220}>
            <AreaChart data={monthly_income_series}>
              <defs>
                <linearGradient id="incGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%"  stopColor="#4CAF50" stopOpacity={0.3} />
                  <stop offset="95%" stopColor="#4CAF50" stopOpacity={0.02} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
              <XAxis dataKey="month" tick={{ fontSize: 9 }} />
              <YAxis tick={{ fontSize: 9 }} tickFormatter={v => `${(v/1000).toFixed(0)}k`} />
              <Tooltip formatter={v => [formatKES(v), 'Net Income']} />
              <Area type="monotone" dataKey="income" stroke="#2E7D32" fill="url(#incGrad)" strokeWidth={2} name="Net Income" />
              {/* Trend line approx: just show ref line at avg */}
              <ReferenceLine y={income_summary?.avg_monthly_income} stroke="#1565C0" strokeDasharray="4 4"
                label={{ value: 'Avg', position: 'right', fontSize: 9, fill: '#1565C0' }} />
            </AreaChart>
          </ResponsiveContainer>
          <div className="mt-2 text-xs text-gray-400 px-1">
            Dashed line = average monthly income ({formatKES(income_summary?.avg_monthly_income)}).
            Trend: {trendArrow} {formatKES(Math.abs(trendPerMonth))}/month {trendPerMonth >= 0 ? 'growth' : 'decline'}.
          </div>
        </Section>
      )}

      <Section title="Lender Scorecard">
        <table className="w-full text-sm">
          <thead className="bg-green-50"><tr>
            <th className="text-left px-4 py-2">Metric</th>
            <th className="text-right px-4 py-2">Value</th>
            <th className="text-left px-4 py-2">Benchmark</th>
            <th className="text-center px-4 py-2">Signal</th>
          </tr></thead>
          <tbody>
            {scorecardRows.map(row => {
              const sc = scorecard?.[row.key];
              return (
                <tr key={row.key} className={`border-t hover:bg-gray-50 ${row.key === 'income_trend' ? 'bg-blue-50' : ''}`}>
                  <td className="px-4 py-2 font-medium">{row.label}{row.key === 'income_trend' && <span className="ml-2 text-xs text-blue-600">(creditworthiness signal)</span>}</td>
                  <td className="px-4 py-2 text-right font-semibold">
                    {sc?.value != null ? (row.key === 'income_trend' ? `${sc.value >= 0 ? '+' : ''}${formatKES(sc.value)}/mo` : `${sc.value}${row.unit}`) : '—'}
                  </td>
                  <td className="px-4 py-2 text-xs text-gray-400">{row.bench}</td>
                  <td className="px-4 py-2 text-center">{sc ? signalDot(sc.signal) : '—'}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </Section>
    </div>
  );
}

function RepaymentPanel({ data }) {
  const { capacity, monthly_detail, note } = data;

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
        <KpiCard label="Avg Monthly Surplus"      value={formatKES(capacity?.avg_monthly_surplus)}
          signal={capacity?.avg_monthly_surplus >= 0 ? 'green' : 'red'} />
        <KpiCard label="Lean Quarter Surplus"     value={formatKES(capacity?.lean_quarter_surplus)}
          sub="Lowest 3-month average" signal={capacity?.lean_quarter_surplus >= 0 ? 'amber' : 'red'} />
        <KpiCard label="Repayment Capacity (30%)" value={formatKES(capacity?.suggested_max_monthly_repayment)}
          sub="Max comfortable monthly payment" signal="green" />
      </div>

      <div className="bg-green-900 text-white rounded-xl p-5">
        <p className="text-green-300 text-xs font-semibold uppercase tracking-wider mb-1">Suggested Maximum Loan</p>
        <p className="text-4xl font-bold">{formatKES(capacity?.suggested_max_loan)}</p>
        <p className="text-green-300 text-sm mt-2">
          Based on {data.loan_tenure_months}-month tenure ·
          Monthly repayment ≤ {formatKES(capacity?.suggested_max_monthly_repayment)} ·
          Income trend: <span className={capacity?.surplus_trend >= 0 ? 'text-green-300' : 'text-red-300'}>
            {capacity?.trend_label}
          </span>
        </p>
      </div>

      {monthly_detail?.length > 0 && (
        <Section title="Monthly Surplus History">
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={monthly_detail}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
              <XAxis dataKey="month" tick={{ fontSize: 9 }} />
              <YAxis tick={{ fontSize: 9 }} tickFormatter={v => `${(v/1000).toFixed(0)}k`} />
              <ReferenceLine y={0} stroke="#EF5350" strokeDasharray="3" />
              <Tooltip formatter={v => [formatKES(v)]} />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Bar dataKey="income"   fill="#4CAF50" name="Income" />
              <Bar dataKey="expenses" fill="#EF9A9A" name="Expenses" />
            </BarChart>
          </ResponsiveContainer>
        </Section>
      )}

      <div className="bg-blue-50 border border-blue-200 rounded-xl p-4 text-sm text-blue-800">
        <p className="font-semibold mb-1">Methodology Note</p>
        <p>{note}</p>
      </div>
    </div>
  );
}

// ══════════════════════════════════════════════════════════════════════════════
// WEATHER CORRELATION PANEL
// ══════════════════════════════════════════════════════════════════════════════

function WeatherCorrelationPanel({ data }) {
  if (!data) return <Empty />;
  if (data.error) return <div className="bg-red-50 rounded-xl p-6 text-red-700 text-sm">{data.error}</div>;

  // Support both old format (correlation_coefficient) and new format (overall.pearson_r)
  const overall   = data.overall || {};
  const r         = overall.pearson_r   ?? data.correlation_coefficient;
  const p         = overall.p_value     ?? data.p_value;
  const sig       = p != null && p < 0.05;
  const monthly   = data.monthly_overlay || data.monthly_data || [];
  const perField  = data.per_field_correlation || [];
  const drySpell  = data.dry_spell_impact;
  const seasonCtx = data.weather_adjusted_context;

  return (
    <div className="space-y-4">
      {/* KPIs */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <KpiCard label="Pearson r (overall)" value={r != null ? Number(r).toFixed(3) : '—'}
          signal={Math.abs(r || 0) > 0.5 ? 'green' : 'amber'} />
        <KpiCard label="p-value" value={p != null ? Number(p).toFixed(4) : '—'}
          signal={sig ? 'green' : 'amber'} />
        <KpiCard label="Significant?" value={sig ? 'Yes (p < 0.05)' : 'Not significant'}
          signal={sig ? 'green' : 'amber'} />
        <KpiCard label="Strength" value={overall.strength || (Math.abs(r||0)>0.7?'strong':Math.abs(r||0)>0.4?'moderate':'weak')}
          signal={Math.abs(r||0)>0.5?'green':'amber'} />
      </div>

      {/* Interpretation */}
      {(overall.interpretation || r != null) && (
        <div className="bg-white rounded-xl shadow-sm p-4 text-sm text-gray-700">
          <p className="font-semibold text-gray-800 mb-1">Interpretation</p>
          <p>{overall.interpretation || (sig
            ? `Statistically significant correlation (r=${Number(r).toFixed(3)}, p=${Number(p).toFixed(3)}).`
            : `No statistically significant correlation found (r=${Number(r).toFixed(3)}, p=${Number(p).toFixed(3)}).`)}</p>
        </div>
      )}

      {/* Per-field correlation */}
      {perField.length > 0 && (
        <Section title="Rainfall Sensitivity by Field">
          <table className="w-full text-sm">
            <thead className="bg-green-50"><tr>
              <th className="text-left px-4 py-2">Field</th>
              <th className="text-right px-4 py-2">Pearson r</th>
              <th className="text-left px-4 py-2">Sensitivity</th>
              <th className="text-center px-4 py-2">Significant</th>
            </tr></thead>
            <tbody>
              {perField.map((f, i) => (
                <tr key={i} className="border-t hover:bg-gray-50">
                  <td className="px-4 py-2 font-medium">{f.field_name}</td>
                  <td className="px-4 py-2 text-right">{Number(f.pearson_r).toFixed(3)}</td>
                  <td className="px-4 py-2">
                    <span className={`text-xs px-2 py-0.5 rounded-full ${
                      f.interpretation === 'strong' ? 'bg-green-100 text-green-700' :
                      f.interpretation === 'moderate' ? 'bg-yellow-100 text-yellow-700' :
                      'bg-gray-100 text-gray-600'
                    }`}>{f.interpretation}</span>
                  </td>
                  <td className="px-4 py-2 text-center">{f.significant ? '✓' : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Section>
      )}

      {/* Monthly deviation overlay — dual axis with deviation shading */}
      {monthly.length > 0 ? (
        <Section title="Rainfall vs Harvest — Actual vs Historical Average">
          <ResponsiveContainer width="100%" height={280}>
            <LineChart data={monthly}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
              <XAxis dataKey="month" tick={{ fontSize: 9 }} />
              <YAxis yAxisId="kg"   tick={{ fontSize: 9 }} width={50}
                label={{ value: 'KG', angle: -90, position: 'insideLeft', fontSize: 10 }} />
              <YAxis yAxisId="mm"   orientation="right" tick={{ fontSize: 9 }} width={50}
                label={{ value: 'mm', angle: 90, position: 'insideRight', fontSize: 10 }} />
              <Tooltip formatter={(v, n) => [
                n.includes('kg') || n.includes('KG') ? `${Number(v).toFixed(1)} kg` : `${Number(v).toFixed(1)} mm`, n
              ]} />
              <Legend wrapperStyle={{ fontSize: 10 }} />
              <Line yAxisId="kg" type="monotone" dataKey="total_kg"              stroke="#2E7D32" strokeWidth={2}   dot={{ r: 2 }} name="Actual KG" />
              <Line yAxisId="kg" type="monotone" dataKey="historical_avg_kg"     stroke="#A5D6A7" strokeWidth={1.5} dot={false}   strokeDasharray="5 3" name="Hist avg KG" />
              <Line yAxisId="mm" type="monotone" dataKey="rainfall_mm"           stroke="#1565C0" strokeWidth={2}   dot={{ r: 2 }} name="Actual rainfall (mm)" />
              <Line yAxisId="mm" type="monotone" dataKey="historical_avg_rainfall_mm" stroke="#90CAF9" strokeWidth={1.5} dot={false} strokeDasharray="5 3" name="Hist avg rain (mm)" />
            </LineChart>
          </ResponsiveContainer>

          {/* Deviation table */}
          <div className="overflow-x-auto mt-4">
            <table className="w-full text-xs">
              <thead className="bg-gray-50"><tr>
                <th className="text-left px-2 py-1.5">Month</th>
                <th className="text-right px-2 py-1.5">Rainfall</th>
                <th className="text-right px-2 py-1.5">Hist avg</th>
                <th className="text-right px-2 py-1.5">Rain dev</th>
                <th className="text-right px-2 py-1.5">Production</th>
                <th className="text-right px-2 py-1.5">Hist avg</th>
                <th className="text-right px-2 py-1.5">Prod dev</th>
                <th className="text-left px-2 py-1.5">Note</th>
              </tr></thead>
              <tbody>
                {monthly.map((m, i) => {
                  const rainDev = m.rainfall_deviation_pct;
                  const prodDev = m.production_deviation_pct;
                  const isDry   = rainDev != null && rainDev < -20;
                  return (
                    <tr key={i} className={`border-t ${isDry ? 'bg-red-50' : ''}`}>
                      <td className="px-2 py-1 font-medium">{m.month}</td>
                      <td className="px-2 py-1 text-right">{m.rainfall_mm != null ? `${m.rainfall_mm} mm` : '—'}</td>
                      <td className="px-2 py-1 text-right text-gray-400">{m.historical_avg_rainfall_mm} mm</td>
                      <td className={`px-2 py-1 text-right font-medium ${rainDev > 10 ? 'text-blue-600' : rainDev < -10 ? 'text-red-600' : 'text-gray-500'}`}>
                        {rainDev != null ? `${rainDev > 0 ? '+' : ''}${rainDev}%` : '—'}
                      </td>
                      <td className="px-2 py-1 text-right">{m.total_kg != null ? `${m.total_kg} kg` : '—'}</td>
                      <td className="px-2 py-1 text-right text-gray-400">{m.historical_avg_kg != null ? `${m.historical_avg_kg} kg` : '—'}</td>
                      <td className={`px-2 py-1 text-right font-medium ${prodDev > 10 ? 'text-green-600' : prodDev < -10 ? 'text-red-600' : 'text-gray-500'}`}>
                        {prodDev != null ? `${prodDev > 0 ? '+' : ''}${prodDev}%` : '—'}
                      </td>
                      <td className="px-2 py-1 text-gray-500 max-w-xs truncate">{m.note || ''}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Section>
      ) : (
        <Empty text="No overlapping rainfall + harvest data. Check weather data availability." />
      )}

      {/* Dry-spell impact */}
      {drySpell && drySpell.dry_months_identified?.length > 0 && (
        <div className="bg-red-50 border border-red-200 rounded-xl p-4">
          <p className="font-semibold text-red-800 mb-1">Dry Spell Impact</p>
          <div className="grid grid-cols-3 gap-4 mt-2 mb-3 text-center">
            <div><p className="text-xs text-gray-500">Dry months</p>
              <p className="font-bold text-red-700">{drySpell.dry_months_identified.length}</p></div>
            <div><p className="text-xs text-gray-500">Avg prod drop</p>
              <p className="font-bold text-red-700">{drySpell.avg_production_drop_pct}%</p></div>
            <div><p className="text-xs text-gray-500">KG lost vs avg</p>
              <p className="font-bold text-red-700">{formatKg(drySpell.total_kg_lost_vs_average)}</p></div>
          </div>
          <p className="text-xs text-red-700">{drySpell.insight}</p>
        </div>
      )}

      {/* Season context */}
      {seasonCtx && (
        <div className="bg-blue-50 border border-blue-200 rounded-xl p-4 text-sm">
          <p className="font-semibold text-blue-900 mb-1">Current Season Outlook</p>
          <p className="text-blue-800 text-xs">{seasonCtx.current_quarter_rainfall_vs_avg}</p>
          <p className="text-blue-700 text-xs mt-1">{seasonCtx.expected_production_impact}</p>
        </div>
      )}
    </div>
  );
}

// ══════════════════════════════════════════════════════════════════════════════
// FORECAST PANEL
// ══════════════════════════════════════════════════════════════════════════════

function ForecastPanel({ data }) {
  if (!data) return <Empty />;

  const months = data.months || [];

  // No monthly data — forecasting requires 12 months of records
  if (months.length === 0) {
    return (
      <div className="bg-white rounded-xl shadow-sm p-8 text-center space-y-2">
        <p className="text-amber-700 font-semibold">Forecast not yet available</p>
        <p className="text-gray-500 text-sm">
          Harvest forecasting requires at least 12 months of delivery records.
          Continue recording deliveries and payments to unlock this feature.
        </p>
        <div className="mt-4 bg-amber-50 border border-amber-200 rounded-lg p-4 text-sm text-amber-800 text-left max-w-md mx-auto">
          <p className="font-semibold mb-1">What this report will show when ready:</p>
          <ul className="list-disc list-inside space-y-1 text-xs">
            <li>Projected income for the next quarter with confidence intervals (upper/lower)</li>
            <li>Monthly breakdown: predicted KG × avg price/kg × deduction rate</li>
            <li>Model: STL seasonal decomposition (statsmodels)</li>
          </ul>
        </div>
        {data.avg_price_per_kg > 0 && (
          <div className="mt-3 grid grid-cols-2 gap-3 max-w-xs mx-auto">
            <KpiCard label="Avg Price/KG (3m)" value={`KES ${data.avg_price_per_kg?.toFixed(2)}`} />
            <KpiCard label="Deduction Rate" value={`${(data.avg_deduction_ratio * 100)?.toFixed(1)}%`} color="amber" />
          </div>
        )}
      </div>
    );
  }

  const totalNetKES   = months.reduce((s, m) => s + (m.predicted_net_kes || 0), 0);
  const totalKG       = months.reduce((s, m) => s + (m.predicted_kg || 0), 0);
  const firstMonth    = months[0]?.month || '—';
  const lastMonth     = months[months.length - 1]?.month || '—';

  // Reshape for chart
  const chartData = months.map(m => ({
    month:   m.month,
    income:  m.predicted_net_kes,
    upper:   m.upper_net_kes,
    lower:   m.lower_net_kes,
    kg:      m.predicted_kg,
  }));

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <KpiCard label="Forecast Period"   value={`${firstMonth} → ${lastMonth}`} />
        <KpiCard label="Projected Net KES" value={formatKES(totalNetKES)} />
        <KpiCard label="Projected KG"      value={formatKg(totalKG)} />
        <KpiCard label="Avg Price / KG"    value={`KES ${data.avg_price_per_kg?.toFixed(2)}`} />
      </div>

      <Section title="Projected Monthly Income (Net KES) with Confidence Range">
        <ResponsiveContainer width="100%" height={240}>
          <AreaChart data={chartData}>
            <defs>
              <linearGradient id="fg2" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%"  stopColor="#4CAF50" stopOpacity={0.35} />
                <stop offset="95%" stopColor="#4CAF50" stopOpacity={0.05} />
              </linearGradient>
            </defs>
            <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
            <XAxis dataKey="month" tick={{ fontSize: 10 }} />
            <YAxis tick={{ fontSize: 10 }} width={70} tickFormatter={v => `${(v/1000).toFixed(0)}k`} />
            <Tooltip formatter={(v, name) => [
              name === 'KG' ? `${Number(v).toFixed(1)} kg` : formatKES(v), name
            ]} />
            <Legend wrapperStyle={{ fontSize: 11 }} />
            <Area type="monotone" dataKey="upper"  stroke="none"    fill="#C8E6C9" name="Upper bound" />
            <Area type="monotone" dataKey="income" stroke="#2E7D32" fill="url(#fg2)" strokeWidth={2} name="Projected Net" />
            <Area type="monotone" dataKey="lower"  stroke="none"    fill="#fff"     name="Lower bound" />
          </AreaChart>
        </ResponsiveContainer>
      </Section>

      <Section title="Projected KG by Month">
        <ResponsiveContainer width="100%" height={200}>
          <BarChart data={chartData}>
            <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
            <XAxis dataKey="month" tick={{ fontSize: 10 }} />
            <YAxis tick={{ fontSize: 10 }} width={55} />
            <Tooltip formatter={(v) => [`${Number(v).toFixed(1)} kg`, 'Projected KG']} />
            <Bar dataKey="kg" fill="#43A047" name="KG" />
          </BarChart>
        </ResponsiveContainer>
      </Section>

      <div className="bg-blue-50 border border-blue-200 rounded-xl p-4 text-sm text-blue-800">
        <p className="font-semibold mb-1">Methodology</p>
        <p>
          Harvest projected using STL seasonal decomposition (statsmodels). Income = projected KG × average net price/kg
          (last 3 months: KES {data.avg_price_per_kg?.toFixed(2)}/kg after {(data.avg_deduction_ratio * 100)?.toFixed(1)}% deductions).
          Confidence bands show upper/lower seasonal variation.
        </p>
      </div>
    </div>
  );
}
