import React, { useEffect, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts';
import { api, formatKg, formatDate, formatKES } from '../api';

const PHASE_COLORS = {
  active_pruning: 'bg-orange-100 text-orange-800 border-orange-300',
  zero_yield: 'bg-red-100 text-red-800 border-red-300',
  recovery: 'bg-yellow-100 text-yellow-800 border-yellow-300',
  mature: 'bg-green-100 text-green-800 border-green-300',
  decline: 'bg-gray-100 text-gray-700 border-gray-300',
};

const PHASE_LABELS = {
  active_pruning: 'Active Pruning',
  zero_yield: 'Zero Yield',
  recovery: 'Recovery',
  mature: 'Mature',
  decline: 'Decline',
};

const RAINFALL_LABELS = {
  low: 'Low rainfall',
  moderate: 'Moderate rainfall',
  high: 'High rainfall',
};

export default function FieldDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [field, setField] = useState(null);
  const [yieldData, setYieldData] = useState([]);
  const [deliveries, setDeliveries] = useState([]);
  const [fertHistory, setFertHistory] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!id) return;
    const end = new Date().toISOString().slice(0, 10);
    const start = new Date(Date.now() - 365 * 86400000).toISOString().slice(0, 10);
    Promise.all([
      api.get(`/api/v1/fields/${id}`),
      api.get(`/api/v1/fields/${id}/yield?start_date=${start}&end_date=${end}`),
      api.get(`/api/v1/deliveries/?field_id=${id}`),
      api.get(`/api/v1/fertilizer/impact/${id}`).catch(() => ({ data: [] })),
    ]).then(([f, y, d, fert]) => {
      setField(f?.data || null);
      const raw = y?.data || [];
      setYieldData(Array.isArray(raw) ? raw : [raw]);
      const allDeliveries = d?.data || [];
      setDeliveries(allDeliveries.slice(0, 20));
      setFertHistory(fert?.data || []);
    }).finally(() => setLoading(false));
  }, [id]);

  if (loading) return <div className="text-green-700 p-8">Loading...</div>;
  if (!field) return <div className="text-red-500 p-8">Field not found.</div>;

  const STATUS_COLORS = {
    active: 'bg-green-100 text-green-800',
    pruned: 'bg-amber-100 text-amber-800',
    resting: 'bg-gray-100 text-gray-600',
  };

  const phaseClass = field.pruning_phase
    ? (PHASE_COLORS[field.pruning_phase] || 'bg-gray-100 text-gray-600 border-gray-200')
    : null;

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-3 flex-wrap">
        <button onClick={() => navigate('/fields')} className="text-green-700 hover:underline text-sm">← Fields</button>
        <h1 className="text-2xl font-bold text-green-900">{field.name}</h1>
        <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${STATUS_COLORS[field.status] || STATUS_COLORS.active}`}>
          {field.status}
        </span>
        {field.pruning_phase && (
          <span className={`inline-flex items-center px-2 py-0.5 rounded border text-xs font-medium ${phaseClass}`}>
            Phase: {PHASE_LABELS[field.pruning_phase] || field.pruning_phase}
          </span>
        )}
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div className="bg-white rounded-lg shadow p-4">
          <p className="text-xs text-gray-500">Acreage</p>
          <p className="text-xl font-bold text-green-900">{parseFloat(field.acreage).toFixed(3)} ac</p>
        </div>
        <div className="bg-white rounded-lg shadow p-4">
          <p className="text-xs text-gray-500">Location</p>
          <p className="text-xl font-bold text-green-900">{field.location || '-'}</p>
        </div>
        {yieldData[0] && (
          <>
            <div className="bg-white rounded-lg shadow p-4">
              <p className="text-xs text-gray-500">Total Yield (12mo)</p>
              <p className="text-xl font-bold text-green-900">{formatKg(yieldData[0].total_kilos)}</p>
            </div>
            <div className="bg-white rounded-lg shadow p-4">
              <p className="text-xs text-gray-500">Yield / Acre</p>
              <p className="text-xl font-bold text-green-900">{formatKg(yieldData[0].yield_per_acre)}/ac</p>
            </div>
          </>
        )}
      </div>

      {yieldData.length > 0 && yieldData[0]?.monthly && (
        <div className="bg-white rounded-lg shadow p-4">
          <h2 className="font-semibold text-gray-700 mb-4">Monthly Yield (kg/acre)</h2>
          <ResponsiveContainer width="100%" height={220}>
            <LineChart data={yieldData[0].monthly}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="month" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip formatter={(v) => [`${Number(v).toFixed(1)} kg/ac`, 'Yield/acre']} />
              <Line type="monotone" dataKey="yield_per_acre" stroke="#2E7D32" strokeWidth={2} dot={{ r: 3 }} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}

      {/* Fertilizer history section */}
      {fertHistory.length > 0 && (
        <div className="bg-white rounded-lg shadow overflow-hidden">
          <div className="px-4 py-3 border-b">
            <h2 className="font-semibold text-gray-700">Fertilizer History</h2>
            <p className="text-xs text-gray-400">N applied, yield impact, and rainfall context per application</p>
          </div>
          <table className="w-full text-sm">
            <thead className="bg-green-50">
              <tr>
                <th className="text-left px-4 py-2">Date</th>
                <th className="text-left px-4 py-2">Input</th>
                <th className="text-right px-4 py-2">N applied</th>
                <th className="text-right px-4 py-2">N/acre</th>
                <th className="text-right px-4 py-2">kg change</th>
                <th className="text-left px-4 py-2">Rainfall</th>
              </tr>
            </thead>
            <tbody>
              {fertHistory.map((i, idx) => {
                const change = Number((i.post_kg_per_acre || i.post_kg || 0)) - Number((i.pre_kg_per_acre || i.pre_kg || 0));
                return (
                  <tr key={idx} className="border-t">
                    <td className="px-4 py-2 text-gray-500">{formatDate(i.allocation_date || i.date)}</td>
                    <td className="px-4 py-2">
                      <div className="font-medium">{i.item_name || '-'}</div>
                      {i.fertilizer_formulation && <div className="text-xs text-gray-400">{i.fertilizer_formulation}</div>}
                    </td>
                    <td className="px-4 py-2 text-right text-blue-700">
                      {i.n_applied_kg != null ? `${Number(i.n_applied_kg).toFixed(1)} kg` : '-'}
                    </td>
                    <td className="px-4 py-2 text-right text-blue-600">
                      {i.n_per_acre != null ? `${Number(i.n_per_acre).toFixed(2)} kg/ac` : '-'}
                    </td>
                    <td className={`px-4 py-2 text-right font-medium ${change >= 0 ? 'text-green-700' : 'text-red-600'}`}>
                      {change >= 0 ? '+' : ''}{change.toFixed(1)} kg/ac
                    </td>
                    <td className="px-4 py-2 text-gray-500 text-xs">
                      {i.rainfall_7d_after != null ? `${Number(i.rainfall_7d_after).toFixed(0)} mm (7d)` : ''}
                      {i.rainfall_context && (
                        <span className={`ml-1 px-1 rounded ${i.rainfall_context === 'high' ? 'bg-blue-100 text-blue-700' : i.rainfall_context === 'moderate' ? 'bg-green-100 text-green-700' : 'bg-gray-100 text-gray-600'}`}>
                          {RAINFALL_LABELS[i.rainfall_context] || i.rainfall_context}
                        </span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {deliveries.length > 0 && (
        <div className="bg-white rounded-lg shadow overflow-hidden">
          <div className="px-4 py-3 border-b">
            <h2 className="font-semibold text-gray-700">Recent Deliveries</h2>
          </div>
          <table className="w-full text-sm">
            <thead className="bg-green-50">
              <tr>
                <th className="text-left px-4 py-2">Date</th>
                <th className="text-left px-4 py-2">Factory</th>
                <th className="text-right px-4 py-2">Total kg</th>
                <th className="text-left px-4 py-2">Source</th>
              </tr>
            </thead>
            <tbody>
              {deliveries.map((d) => (
                <tr key={d.id} className="border-t">
                  <td className="px-4 py-2">{formatDate(d.date)}</td>
                  <td className="px-4 py-2">{d.factory_name || '-'}</td>
                  <td className="px-4 py-2 text-right">{formatKg(d.total_kilos)}</td>
                  <td className="px-4 py-2">
                    <span className={`px-2 py-0.5 rounded text-xs ${d.source === 'auto_sms' ? 'bg-blue-100 text-blue-700' : 'bg-gray-100 text-gray-600'}`}>
                      {d.source}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
