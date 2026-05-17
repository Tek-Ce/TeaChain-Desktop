import React, { useEffect, useState } from 'react';
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer,
} from 'recharts';
import { api, formatKg } from '../api';

const MONTHS = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
const TABS = ['impact', 'type-comparison', 'seasonal'];

export default function FertilizerAnalysis() {
  const [fields, setFields] = useState([]);
  const [fieldId, setFieldId] = useState('');
  const [tab, setTab] = useState('impact');
  const [impact, setImpact] = useState([]);
  const [seasonal, setSeasonal] = useState([]);
  const [typeComparison, setTypeComparison] = useState([]);
  const [loading, setLoading] = useState(true);
  const [typeLoading, setTypeLoading] = useState(false);

  useEffect(() => {
    Promise.all([
      api.get('/api/v1/fields/').then((r) => setFields(r?.data || [])),
      api.get('/api/v1/fertilizer/seasonal').then((r) => setSeasonal(r?.data || [])),
    ]).finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (!fieldId) { setImpact([]); return; }
    api.get(`/api/v1/fertilizer/impact/${fieldId}`).then((r) => setImpact(r?.data || []));
  }, [fieldId]);

  useEffect(() => {
    if (tab !== 'type-comparison') return;
    setTypeLoading(true);
    const url = fieldId
      ? `/api/v1/fertilizer/type-comparison?field_id=${fieldId}`
      : '/api/v1/fertilizer/type-comparison';
    api.get(url).then((r) => setTypeComparison(r?.data || [])).finally(() => setTypeLoading(false));
  }, [tab, fieldId]);

  if (loading) return <div className="text-green-700 p-8">Loading...</div>;

  const barData = impact.map((i) => ({
    name: i.item_name || i.allocation_date,
    'Pre-application': Number(i.pre_kg_per_acre || 0).toFixed(1),
    'Post-application': Number(i.post_kg_per_acre || 0).toFixed(1),
  }));

  const seasonalData = seasonal
    .map((s) => ({
      month: MONTHS[(s.month || 1) - 1],
      kg_change: Number(s.avg_kg_change_per_acre || s.avg_kg_change || 0).toFixed(1),
    }))
    .sort((a, b) => Number(b.kg_change) - Number(a.kg_change));

  const typeBarData = typeComparison.map((t) => ({
    name: t.fertilizer_type || t.formulation || 'Unknown',
    'Avg Efficiency (kg/kg N)': Number(t.avg_efficiency_kg_per_kg_n || 0).toFixed(2),
    'Avg Yield Change (kg/ac)': Number(t.avg_kg_change || 0).toFixed(1),
  }));

  const tabClass = (t) =>
    `px-4 py-2 text-sm font-medium rounded-t-lg border-b-2 ${
      tab === t ? 'border-green-600 text-green-700' : 'border-transparent text-gray-500 hover:text-gray-700'
    }`;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-green-900">Fertilizer Impact</h1>
        <p className="text-gray-500 text-sm">Yield changes before and after fertilizer application (in kg)</p>
      </div>

      {/* Field selector */}
      <div>
        <label className="block text-sm text-gray-600 mb-1">Filter by field (optional)</label>
        <select value={fieldId} onChange={(e) => setFieldId(e.target.value)}
          className="border rounded-lg px-3 py-2 text-sm w-full max-w-xs">
          <option value="">-- All fields --</option>
          {fields.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
        </select>
      </div>

      {/* Tabs */}
      <div className="border-b flex gap-1">
        <button className={tabClass('impact')} onClick={() => setTab('impact')}>Per-Application Impact</button>
        <button className={tabClass('type-comparison')} onClick={() => setTab('type-comparison')}>Type Comparison</button>
        <button className={tabClass('seasonal')} onClick={() => setTab('seasonal')}>Seasonal Patterns</button>
      </div>

      {/* Tab: Impact */}
      {tab === 'impact' && (
        <>
          {!fieldId && (
            <div className="bg-amber-50 border border-amber-200 rounded-lg p-4 text-sm text-amber-800">
              Select a field above to see per-application impact data.
            </div>
          )}
          {fieldId && (
            <div className="bg-white rounded-lg shadow p-4">
              <h2 className="font-semibold text-gray-700 mb-1">kg/acre — 60 days before vs after each application</h2>
              <p className="text-xs text-gray-400 mb-4">Y-axis shows kg/acre, not revenue</p>
              {barData.length === 0 ? (
                <div className="text-center text-gray-400 py-12">No fertilizer allocations found for this field.</div>
              ) : (
                <ResponsiveContainer width="100%" height={260}>
                  <BarChart data={barData}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="name" tick={{ fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 11 }} label={{ value: 'kg/acre', angle: -90, position: 'insideLeft', style: { fontSize: 11 } }} />
                    <Tooltip formatter={(v) => [`${v} kg/ac`]} />
                    <Legend />
                    <Bar dataKey="Pre-application" fill="#9E9E9E" />
                    <Bar dataKey="Post-application" fill="#4CAF50" />
                  </BarChart>
                </ResponsiveContainer>
              )}
            </div>
          )}

          {impact.length > 0 && (
            <div className="bg-white rounded-lg shadow overflow-hidden">
              <div className="px-4 py-3 border-b">
                <h2 className="font-semibold text-gray-700">Application Details</h2>
              </div>
              <table className="w-full text-sm">
                <thead className="bg-green-50">
                  <tr>
                    <th className="text-left px-4 py-2">Input</th>
                    <th className="text-right px-4 py-2">N applied (kg)</th>
                    <th className="text-right px-4 py-2">N/acre</th>
                    <th className="text-right px-4 py-2">Pre (kg/ac)</th>
                    <th className="text-right px-4 py-2">Post (kg/ac)</th>
                    <th className="text-right px-4 py-2">Change</th>
                  </tr>
                </thead>
                <tbody>
                  {impact.map((i, idx) => {
                    const pre = Number(i.pre_kg_per_acre || i.pre_kg || 0);
                    const post = Number(i.post_kg_per_acre || i.post_kg || 0);
                    const change = post - pre;
                    return (
                      <tr key={idx} className="border-t">
                        <td className="px-4 py-2">
                          <div>{i.item_name || '-'}</div>
                          {i.fertilizer_formulation && (
                            <div className="text-xs text-gray-400">{i.fertilizer_formulation}</div>
                          )}
                        </td>
                        <td className="px-4 py-2 text-right text-blue-700">
                          {i.n_applied_kg != null ? Number(i.n_applied_kg).toFixed(1) : '-'}
                        </td>
                        <td className="px-4 py-2 text-right text-blue-700">
                          {i.n_per_acre != null ? Number(i.n_per_acre).toFixed(2) : '-'}
                        </td>
                        <td className="px-4 py-2 text-right">{pre.toFixed(1)}</td>
                        <td className="px-4 py-2 text-right">{post.toFixed(1)}</td>
                        <td className={`px-4 py-2 text-right font-bold ${change >= 0 ? 'text-green-700' : 'text-red-600'}`}>
                          {change >= 0 ? '+' : ''}{change.toFixed(1)} kg/ac
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}

      {/* Tab: Type Comparison */}
      {tab === 'type-comparison' && (
        <>
          {typeLoading ? (
            <div className="text-green-700 p-4">Loading type comparison...</div>
          ) : typeComparison.length === 0 ? (
            <div className="bg-white rounded-lg shadow p-12 text-center text-gray-400">
              No fertilizer application data available for comparison.
            </div>
          ) : (
            <>
              <div className="bg-white rounded-lg shadow p-4">
                <h2 className="font-semibold text-gray-700 mb-1">Efficiency by Fertilizer Type</h2>
                <p className="text-xs text-gray-400 mb-4">kg yield change per kg of nitrogen applied</p>
                <ResponsiveContainer width="100%" height={260}>
                  <BarChart data={typeBarData} layout="vertical">
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis type="number" tick={{ fontSize: 11 }} />
                    <YAxis dataKey="name" type="category" width={120} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend />
                    <Bar dataKey="Avg Efficiency (kg/kg N)" fill="#2E7D32" />
                  </BarChart>
                </ResponsiveContainer>
              </div>

              <div className="bg-white rounded-lg shadow overflow-hidden">
                <div className="px-4 py-3 border-b">
                  <h2 className="font-semibold text-gray-700">Type Comparison Table</h2>
                </div>
                <table className="w-full text-sm">
                  <thead className="bg-green-50">
                    <tr>
                      <th className="text-left px-4 py-2">Fertilizer Type</th>
                      <th className="text-right px-4 py-2">Events</th>
                      <th className="text-right px-4 py-2">Avg kg Change</th>
                      <th className="text-right px-4 py-2">Avg N/acre</th>
                      <th className="text-right px-4 py-2">Efficiency (kg/kg N)</th>
                      <th className="text-left px-4 py-2">Best Season</th>
                    </tr>
                  </thead>
                  <tbody>
                    {typeComparison.map((t, idx) => (
                      <tr key={idx} className="border-t">
                        <td className="px-4 py-2">
                          <div className="font-medium">{t.fertilizer_type || t.item_name || 'Unknown'}</div>
                          {t.formulation && <div className="text-xs text-gray-400">{t.formulation}</div>}
                        </td>
                        <td className="px-4 py-2 text-right">{t.event_count || '-'}</td>
                        <td className={`px-4 py-2 text-right font-medium ${Number(t.avg_kg_change) >= 0 ? 'text-green-700' : 'text-red-600'}`}>
                          {Number(t.avg_kg_change) >= 0 ? '+' : ''}{Number(t.avg_kg_change || 0).toFixed(1)} kg/ac
                        </td>
                        <td className="px-4 py-2 text-right text-blue-700">
                          {t.avg_n_per_acre != null ? Number(t.avg_n_per_acre).toFixed(2) : '-'}
                        </td>
                        <td className="px-4 py-2 text-right font-mono">
                          {t.avg_efficiency_kg_per_kg_n != null ? Number(t.avg_efficiency_kg_per_kg_n).toFixed(2) : '-'}
                        </td>
                        <td className="px-4 py-2 text-gray-600 capitalize">
                          {t.best_season || '-'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </>
      )}

      {/* Tab: Seasonal */}
      {tab === 'seasonal' && (
        <>
          {seasonalData.length === 0 ? (
            <div className="bg-white rounded-lg shadow p-12 text-center text-gray-400">
              No seasonal data available yet.
            </div>
          ) : (
            <div className="bg-white rounded-lg shadow p-4">
              <h2 className="font-semibold text-gray-700 mb-4">Best Months for Fertilizer Application (Farm-wide)</h2>
              <div className="space-y-2">
                {seasonalData.map((s, i) => (
                  <div key={s.month} className="flex items-center gap-3">
                    <span className="text-xs text-gray-500 w-6">{i + 1}.</span>
                    <span className="w-8 text-sm font-medium">{s.month}</span>
                    <div className="flex-1 bg-gray-100 rounded-full h-3">
                      <div className="bg-green-500 h-3 rounded-full" style={{
                        width: `${Math.max(0, Math.min(100, (Number(s.kg_change) / (Math.abs(Number(seasonalData[0]?.kg_change)) || 1)) * 100))}%`
                      }} />
                    </div>
                    <span className={`text-sm font-mono w-20 text-right ${Number(s.kg_change) >= 0 ? 'text-green-700' : 'text-red-600'}`}>
                      {Number(s.kg_change) >= 0 ? '+' : ''}{s.kg_change} kg/ac
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
