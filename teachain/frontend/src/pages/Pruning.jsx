import React, { useEffect, useState } from 'react';
import {
  AreaChart, Area, LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer,
} from 'recharts';
import { api, formatKES, formatDate, formatKg } from '../api';

const EMPTY = { field_id: '', date: '', prune_start_date: '', prune_end_date: '', cost: '', notes: '' };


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

function PhaseBadge({ phase }) {
  if (!phase) return null;
  const cls = PHASE_COLORS[phase] || 'bg-gray-100 text-gray-600 border-gray-200';
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded border text-xs font-medium ${cls}`}>
      {PHASE_LABELS[phase] || phase}
    </span>
  );
}

export default function Pruning() {
  const [records, setRecords] = useState([]);
  const [fields, setFields] = useState([]);
  const [advisory, setAdvisory] = useState(null);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY);
  const [recovery, setRecovery] = useState(null);
  const [error, setError] = useState('');

  const load = () =>
    Promise.all([
      api.get('/api/v1/pruning/').then((r) => setRecords(r?.data || [])),
      api.get('/api/v1/fields/').then((r) => setFields(r?.data || [])),
    ]).finally(() => setLoading(false));

  useEffect(() => { load(); }, []);

  // Load pruning advisory for the first field that has pruning records, fallback to first field
  useEffect(() => {
    if (fields.length === 0) return;
    const fieldWithRecord = records.length > 0
      ? fields.find((f) => f.id === records[0].field_id)
      : null;
    const targetField = fieldWithRecord || fields[0];
    if (!targetField) return;
    api.get(`/api/v1/advisory/pruning?field_id=${targetField.id}`)
      .then((r) => setAdvisory(r?.data || null));
  }, [fields, records]);

  const openAdd = () => { setEditing(null); setForm(EMPTY); setError(''); setShowForm(true); };
  const openEdit = (r) => {
    setEditing(r);
    setForm({
      field_id: r.field_id,
      date: r.date,
      prune_start_date: r.prune_start_date || '',
      prune_end_date: r.prune_end_date || '',
      cost: r.cost,
      notes: r.notes || '',
    });
    setError('');
    setShowForm(true);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    const body = {
      ...form,
      cost: form.cost !== '' ? parseFloat(form.cost) : null,
      prune_start_date: form.prune_start_date || null,
      prune_end_date: form.prune_end_date || null,
    };
    const res = editing
      ? await api.put(`/api/v1/pruning/${editing.id}`, body)
      : await api.post('/api/v1/pruning/', body);
    if (res?.status === 'success') { setShowForm(false); load(); }
    else setError(res?.detail || res?.message || 'Failed');
  };

  const handleDelete = async (r) => {
    if (!confirm('Delete pruning record?')) return;
    await api.del(`/api/v1/pruning/${r.id}`);
    load();
  };

  const loadRecovery = async (r) => {
    const res = await api.get(`/api/v1/pruning/${r.id}/recovery`);
    const data = res?.data;
    setRecovery({ record: r, data });
  };

  // Plucking area reduction chart data from recovery data
  const pluckingData = recovery?.data?.plucking_area_reduction || [];
  const monthlyCurve = recovery?.data?.monthly_curve || recovery?.data || [];

  const urgencyColor = (u) => ({
    overdue: 'text-red-700 bg-red-50 border-red-200',
    recommended_now: 'text-orange-700 bg-orange-50 border-orange-200',
    plan_soon: 'text-yellow-700 bg-yellow-50 border-yellow-200',
    no_action: 'text-green-700 bg-green-50 border-green-200',
  }[u] || 'text-gray-700 bg-gray-50 border-gray-200');

  if (loading) return <div className="text-green-700 p-8">Loading...</div>;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-green-900">Pruning</h1>
          <p className="text-gray-500 text-sm">Tea bush pruning history and recovery tracking</p>
        </div>
        <button onClick={openAdd} className="bg-green-600 hover:bg-green-700 text-white px-4 py-2 rounded-lg text-sm font-medium">
          + Record Pruning
        </button>
      </div>

      {/* Pruning Advisory Card */}
      {advisory && !advisory.error && (
        <div className={`border rounded-lg p-4 ${urgencyColor(advisory.urgency)}`}>
          <div className="flex items-start justify-between gap-4">
            <div className="flex-1">
              <div className="flex items-center gap-2 mb-1">
                <span className="font-semibold text-sm">Pruning Advisory</span>
                {advisory.current_phase && <PhaseBadge phase={advisory.current_phase} />}
                {advisory.urgency && (
                  <span className="text-xs font-medium capitalize px-2 py-0.5 rounded bg-white/60">
                    {advisory.urgency.replace(/_/g, ' ')}
                  </span>
                )}
              </div>
              <p className="text-sm">{advisory.recommendation}</p>
              {advisory.reasoning && <p className="text-xs mt-1 opacity-75">{advisory.reasoning}</p>}
            </div>
            <div className="text-right text-xs space-y-1 shrink-0">
              {advisory.months_since_last_prune != null && (
                <div><span className="opacity-60">Since last prune:</span> <strong>{advisory.months_since_last_prune} mo</strong></div>
              )}
              {advisory.yield_vs_peak_pct != null && (
                <div><span className="opacity-60">Yield vs peak:</span> <strong>{advisory.yield_vs_peak_pct}%</strong></div>
              )}
              {advisory.typical_cycle_months && (
                <div><span className="opacity-60">Typical cycle:</span> <strong>{advisory.typical_cycle_months} mo</strong></div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Per-field phase overview */}
      {fields.some((f) => f.pruning_phase) && (
        <div className="flex flex-wrap gap-2">
          {fields.map((f) => f.pruning_phase && (
            <div key={f.id} className="flex items-center gap-1.5 bg-white border rounded-lg px-3 py-1.5 text-sm shadow-sm">
              <span className="font-medium text-gray-700">{f.name}</span>
              <PhaseBadge phase={f.pruning_phase} />
            </div>
          ))}
        </div>
      )}

      {records.length === 0 ? (
        <div className="bg-white rounded-lg shadow p-12 text-center text-gray-400">No pruning records yet.</div>
      ) : (
        <div className="bg-white rounded-lg shadow overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-green-50 text-green-900">
              <tr>
                <th className="text-left px-4 py-3">Field</th>
                <th className="text-left px-4 py-3">Record Date</th>
                <th className="text-left px-4 py-3">Prune Start</th>
                <th className="text-left px-4 py-3">Prune End</th>
                <th className="text-right px-4 py-3">Cost</th>
                <th className="text-left px-4 py-3">Notes</th>
                <th className="px-4 py-3"></th>
              </tr>
            </thead>
            <tbody>
              {records.map((r) => {
                const field = fields.find((f) => f.id === r.field_id);
                return (
                  <tr key={r.id} className="border-t hover:bg-gray-50">
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2">
                        <span className="font-medium">{field?.name || r.field_name || '-'}</span>
                        {field?.pruning_phase && <PhaseBadge phase={field.pruning_phase} />}
                      </div>
                    </td>
                    <td className="px-4 py-3">{formatDate(r.date)}</td>
                    <td className="px-4 py-3 text-gray-500">{r.prune_start_date ? formatDate(r.prune_start_date) : '-'}</td>
                    <td className="px-4 py-3 text-gray-500">{r.prune_end_date ? formatDate(r.prune_end_date) : '-'}</td>
                    <td className="px-4 py-3 text-right">
                      {r.cost != null ? formatKES(r.cost) : (
                        <span className="text-gray-400 italic text-xs">Not set</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-gray-500 text-xs">{r.notes || '-'}</td>
                    <td className="px-4 py-3 text-right space-x-2 whitespace-nowrap">
                      <button onClick={() => loadRecovery(r)} className="text-purple-600 hover:underline text-xs">Recovery</button>
                      <button onClick={() => openEdit(r)} className="text-blue-600 hover:underline text-xs">Edit</button>
                      <button onClick={() => handleDelete(r)} className="text-red-500 hover:underline text-xs">Delete</button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {/* Recovery Curve Modal */}
      {recovery && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-2xl p-6 max-h-[90vh] overflow-y-auto">
            <div className="flex justify-between items-center mb-4">
              <div>
                <h2 className="text-lg font-bold text-green-900">Recovery Curve</h2>
                <p className="text-sm text-gray-500">
                  Pruned: {formatDate(recovery.record.date)}
                  {recovery.data?.zero_yield_weeks != null && (
                    <> · Zero-yield period: ~{recovery.data.zero_yield_weeks} weeks</>
                  )}
                </p>
              </div>
              <button onClick={() => setRecovery(null)} className="text-gray-400 hover:text-gray-600 text-xl">✕</button>
            </div>

            {/* Plucking area reduction chart */}
            {pluckingData.length > 0 && (
              <div className="mb-6">
                <h3 className="text-sm font-medium text-gray-700 mb-2">Plucking Area Reduction During Pruning</h3>
                <ResponsiveContainer width="100%" height={160}>
                  <AreaChart data={pluckingData}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="day" tick={{ fontSize: 10 }} label={{ value: 'Day', position: 'insideBottom', offset: -2, style: { fontSize: 10 } }} />
                    <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => `${Math.round(v * 100)}%`}
                      label={{ value: '% area plucking', angle: -90, position: 'insideLeft', style: { fontSize: 10 } }} />
                    <Tooltip formatter={(v) => [`${(v * 100).toFixed(0)}%`]} />
                    <Area type="monotone" dataKey="fraction" stroke="#F57C00" fill="#FFE0B2" name="Plucking area" />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            )}

            {/* Monthly recovery curve */}
            {monthlyCurve.length === 0 ? (
              <p className="text-gray-400 text-center py-8">Not enough delivery data to show recovery curve.</p>
            ) : (
              <ResponsiveContainer width="100%" height={240}>
                <AreaChart data={monthlyCurve}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="month" tick={{ fontSize: 10 }} />
                  <YAxis tick={{ fontSize: 11 }} label={{ value: 'kg/acre', angle: -90, position: 'insideLeft', style: { fontSize: 11 } }} />
                  <Tooltip formatter={(v) => [`${Number(v).toFixed(1)} kg/ac`]} />
                  <Legend />
                  <Area type="monotone" dataKey="pre_avg_kg" stroke="#9E9E9E" fill="#F5F5F5" name="Pre-pruning avg" strokeDasharray="5 5" />
                  <Area type="monotone" dataKey="actual_kg" stroke="#2E7D32" fill="#C8E6C9" name="Actual yield" />
                </AreaChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>
      )}

      {/* Add/Edit Modal */}
      {showForm && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-md p-6">
            <h2 className="text-lg font-bold text-green-900 mb-4">{editing ? 'Edit Record' : 'Record Pruning'}</h2>
            {error && <div className="mb-3 text-red-600 text-sm">{error}</div>}
            <form onSubmit={handleSubmit} className="space-y-3">
              <select required value={form.field_id} onChange={(e) => setForm({ ...form, field_id: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 text-sm">
                <option value="">Select field</option>
                {fields.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
              </select>
              <div>
                <label className="block text-xs text-gray-500 mb-1">Record date</label>
                <input required type="date" value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })}
                  className="w-full border rounded-lg px-3 py-2 text-sm" />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-xs text-gray-500 mb-1">Prune start date (optional)</label>
                  <input type="date" value={form.prune_start_date}
                    onChange={(e) => setForm({ ...form, prune_start_date: e.target.value })}
                    className="w-full border rounded-lg px-3 py-2 text-sm" />
                </div>
                <div>
                  <label className="block text-xs text-gray-500 mb-1">Prune end date (optional)</label>
                  <input type="date" value={form.prune_end_date}
                    onChange={(e) => setForm({ ...form, prune_end_date: e.target.value })}
                    className="w-full border rounded-lg px-3 py-2 text-sm" />
                </div>
              </div>
              <p className="text-xs text-gray-400">If start/end dates are not set, they are estimated from field acreage.</p>
              <div>
                <label className="block text-xs text-gray-500 mb-1">
                  Cost (KES) <span className="text-gray-400">— optional, can be added later</span>
                </label>
                <input type="number" step="0.01" placeholder="e.g. 12000" value={form.cost}
                  onChange={(e) => setForm({ ...form, cost: e.target.value })}
                  className="w-full border rounded-lg px-3 py-2 text-sm" />
              </div>
              <textarea placeholder="Notes (optional)" value={form.notes}
                onChange={(e) => setForm({ ...form, notes: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 text-sm" rows={2} />
              <div className="flex gap-2 pt-2">
                <button type="submit" className="flex-1 bg-green-600 hover:bg-green-700 text-white py-2 rounded-lg text-sm font-medium">
                  {editing ? 'Save' : 'Record'}
                </button>
                <button type="button" onClick={() => setShowForm(false)} className="flex-1 border py-2 rounded-lg text-sm">Cancel</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
