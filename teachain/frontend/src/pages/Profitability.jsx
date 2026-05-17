import React, { useEffect, useState } from 'react';
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts';
import { api, formatKES, formatKg } from '../api';
import StatCard from '../components/StatCard';

export default function Profitability() {
  const today = new Date();
  const defaultEnd = today.toISOString().slice(0, 10);
  const defaultStart = new Date(today.getFullYear(), 0, 1).toISOString().slice(0, 10);

  const [startDate, setStartDate] = useState(defaultStart);
  const [endDate, setEndDate] = useState(defaultEnd);
  const [summary, setSummary] = useState(null);
  const [perField, setPerField] = useState([]);
  const [loading, setLoading] = useState(true);

  const load = () => {
    setLoading(true);
    // /monthly returns a flat summary object for the date range
    // /per-field returns array of per-field breakdown for the date range
    Promise.all([
      api.get(`/api/v1/profitability/monthly?start_date=${startDate}&end_date=${endDate}`),
      api.get(`/api/v1/profitability/per-field?start_date=${startDate}&end_date=${endDate}`),
    ]).then(([s, pf]) => {
      setSummary(s?.data || null);
      setPerField(pf?.data || []);
    }).finally(() => setLoading(false));
  };

  useEffect(() => { load(); }, []);

  // Build single-bar cost breakdown from summary object
  const costStackData = summary ? [
    {
      period: `${startDate} – ${endDate}`,
      Wages: Number(summary.wage_costs || 0),
      Inputs: Number(summary.input_costs || 0),
      Pruning: Number(summary.pruning_costs || 0),
      Other: Number(summary.other_costs || 0),
    }
  ] : [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-green-900">Profitability</h1>
        <p className="text-gray-500 text-sm">Income vs costs analysis</p>
      </div>

      <div className="flex flex-wrap gap-3 items-end">
        <div>
          <label className="block text-xs text-gray-500 mb-1">From</label>
          <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)}
            className="border rounded-lg px-3 py-2 text-sm" />
        </div>
        <div>
          <label className="block text-xs text-gray-500 mb-1">To</label>
          <input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)}
            className="border rounded-lg px-3 py-2 text-sm" />
        </div>
        <button onClick={load} className="bg-green-600 hover:bg-green-700 text-white px-4 py-2 rounded-lg text-sm font-medium">
          Apply
        </button>
      </div>

      {loading ? (
        <div className="text-green-700">Loading...</div>
      ) : (
        <>
          {summary && (
            <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
              <StatCard label="Payment Income" value={formatKES(summary.total_income)} sub="Confirmed payments" color="blue" />
              <StatCard label="Auction Bonuses" value={formatKES(summary.total_bonus || 0)}
                sub="Confirmed bonuses" color="amber" />
              <StatCard label="Total Income" value={formatKES(summary.total_income_incl_bonus || summary.total_income)}
                sub="Payments + bonuses" />
              <StatCard label="Total Costs" value={formatKES(summary.total_costs)} sub="All expenses" color="red" />
              <StatCard label="Net Profit" value={formatKES(summary.profit)}
                sub={summary.profit_margin != null ? `${(summary.profit_margin * 100).toFixed(1)}% margin` : ''}
                color={Number(summary.profit) >= 0 ? 'green' : 'red'} />
            </div>
          )}

          {costStackData.length > 0 && (
            <div className="bg-white rounded-lg shadow p-4">
              <h2 className="font-semibold text-gray-700 mb-4">Cost Breakdown by Month</h2>
              <ResponsiveContainer width="100%" height={250}>
                <BarChart data={costStackData}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="period" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => `${(v/1000).toFixed(0)}k`} />
                  <Tooltip formatter={(v) => formatKES(v)} />
                  <Legend />
                  <Bar dataKey="Wages" stackId="a" fill="#42A5F5" />
                  <Bar dataKey="Inputs" stackId="a" fill="#66BB6A" />
                  <Bar dataKey="Pruning" stackId="a" fill="#FFA726" />
                  <Bar dataKey="Other" stackId="a" fill="#EF5350" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}

          {perField.length > 0 && (
            <div className="bg-white rounded-lg shadow overflow-hidden">
              <div className="px-4 py-3 border-b">
                <h2 className="font-semibold text-gray-700">Per-Field Profitability</h2>
              </div>
              <table className="w-full text-sm">
                <thead className="bg-green-50">
                  <tr>
                    <th className="text-left px-4 py-3">Field</th>
                    <th className="text-right px-4 py-3">Kg</th>
                    <th className="text-right px-4 py-3">Income Share</th>
                    <th className="text-right px-4 py-3">Costs</th>
                    <th className="text-right px-4 py-3">Profit</th>
                  </tr>
                </thead>
                <tbody>
                  {perField.map((f) => (
                    <tr key={f.field_id} className="border-t">
                      <td className="px-4 py-3 font-medium">{f.field_name}</td>
                      <td className="px-4 py-3 text-right">{formatKg(f.total_kilos)}</td>
                      <td className="px-4 py-3 text-right">{formatKES(f.income_attributed)}</td>
                      <td className="px-4 py-3 text-right text-red-600">{formatKES(f.total_costs)}</td>
                      <td className={`px-4 py-3 text-right font-bold ${Number(f.profit) >= 0 ? 'text-green-800' : 'text-red-600'}`}>
                        {formatKES(f.profit)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {!summary && series.length === 0 && (
            <div className="bg-white rounded-lg shadow p-12 text-center text-gray-400">
              No data for the selected period. Record deliveries and payments to see profitability.
            </div>
          )}
        </>
      )}
    </div>
  );
}
