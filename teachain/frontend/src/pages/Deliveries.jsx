import React, { useEffect, useState } from 'react';
import { api, formatDate, formatKg } from '../api';

const EMPTY_FORM = { factory_id: '', date: '', total_kilos: '', field_id: '' };

export default function Deliveries() {
  const [deliveries, setDeliveries] = useState([]);
  const [factories, setFactories] = useState([]);
  const [fields, setFields] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [allocating, setAllocating] = useState(null);
  const [allocations, setAllocations] = useState([{ field_id: '', kilos: '' }]);
  const [error, setError] = useState('');

  const load = () =>
    Promise.all([
      api.get('/api/v1/deliveries/').then((r) => setDeliveries(r?.data || [])),
      api.get('/api/v1/factories/').then((r) => setFactories(r?.data || [])),
      api.get('/api/v1/fields/').then((r) => setFields(r?.data || [])),
    ]).finally(() => setLoading(false));

  useEffect(() => { load(); }, []);

  const openAdd = () => { setEditing(null); setForm(EMPTY_FORM); setError(''); setShowForm(true); };
  const openEdit = (d) => { setEditing(d); setForm({ factory_id: d.factory_id, date: d.date, total_kilos: d.total_kilos, field_id: '' }); setError(''); setShowForm(true); };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    const body = {
      factory_id: form.factory_id,
      date: form.date,
      total_kilos: parseFloat(form.total_kilos),
      ...((!editing && form.field_id) ? { field_id: form.field_id } : {}),
    };
    const res = editing
      ? await api.put(`/api/v1/deliveries/${editing.id}`, body)
      : await api.post('/api/v1/deliveries/', body);
    if (res?.status === 'success') { setShowForm(false); load(); }
    else setError(res?.detail || res?.message || 'Failed');
  };

  const handleDelete = async (d) => {
    if (!confirm('Delete this delivery?')) return;
    await api.del(`/api/v1/deliveries/${d.id}`);
    load();
  };

  const openAllocate = (d) => {
    setAllocating(d);
    setAllocations([{ field_id: '', kilos: '' }]);
    setError('');
  };

  const handleAllocate = async (e) => {
    e.preventDefault();
    setError('');
    const sum = allocations.reduce((s, a) => s + parseFloat(a.kilos || 0), 0);
    if (Math.abs(sum - parseFloat(allocating.total_kilos)) > 0.01) {
      setError(`Allocation sum (${sum.toFixed(1)} kg) must equal total (${parseFloat(allocating.total_kilos).toFixed(1)} kg)`);
      return;
    }
    const res = await api.post(`/api/v1/deliveries/${allocating.id}/allocate`, {
      allocations: allocations.map((a) => ({ field_id: a.field_id, kilos: parseFloat(a.kilos) })),
    });
    if (res?.status === 'success') { setAllocating(null); load(); }
    else setError(res?.detail || res?.message || 'Allocation failed');
  };

  if (loading) return <div className="text-green-700 p-8">Loading...</div>;

  const allocSum = allocations.reduce((s, a) => s + parseFloat(a.kilos || 0), 0);

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-green-900">Deliveries</h1>
          <p className="text-gray-500 text-sm">Green leaf delivery records</p>
        </div>
        <button onClick={openAdd} className="bg-green-600 hover:bg-green-700 text-white px-4 py-2 rounded-lg text-sm font-medium">
          + Record Delivery
        </button>
      </div>

      {deliveries.length === 0 ? (
        <div className="bg-white rounded-lg shadow p-12 text-center text-gray-400">No deliveries yet.</div>
      ) : (
        <div className="bg-white rounded-lg shadow overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-green-50 text-green-900">
              <tr>
                <th className="text-left px-4 py-3">Date</th>
                <th className="text-left px-4 py-3">Factory</th>
                <th className="text-right px-4 py-3">Total kg</th>
                <th className="text-left px-4 py-3">Source</th>
                <th className="text-left px-4 py-3">Allocated</th>
                <th className="px-4 py-3"></th>
              </tr>
            </thead>
            <tbody>
              {deliveries.map((d) => (
                <tr key={d.id} className="border-t hover:bg-gray-50">
                  <td className="px-4 py-3">{formatDate(d.date)}</td>
                  <td className="px-4 py-3">{d.factory_name || factories.find(f => f.id === d.factory_id)?.name || '-'}</td>
                  <td className="px-4 py-3 text-right font-mono">{formatKg(d.total_kilos)}</td>
                  <td className="px-4 py-3">
                    <span className={`px-2 py-0.5 rounded text-xs ${d.source === 'auto_sms' ? 'bg-blue-100 text-blue-700' : 'bg-gray-100 text-gray-600'}`}>
                      {d.source}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    {d.is_allocated
                      ? <span className="text-green-600 text-xs font-medium">Yes</span>
                      : <button onClick={() => openAllocate(d)} className="text-amber-600 text-xs font-medium hover:underline">Allocate</button>}
                  </td>
                  <td className="px-4 py-3 text-right space-x-2 whitespace-nowrap">
                    <button onClick={() => openEdit(d)} className="text-blue-600 hover:underline text-xs">Edit</button>
                    <button onClick={() => handleDelete(d)} className="text-red-500 hover:underline text-xs">Delete</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Add/Edit Delivery Modal */}
      {showForm && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-md p-6">
            <h2 className="text-lg font-bold text-green-900 mb-4">{editing ? 'Edit Delivery' : 'Record Delivery'}</h2>
            {error && <div className="mb-3 text-red-600 text-sm">{error}</div>}
            <form onSubmit={handleSubmit} className="space-y-3">
              <select required value={form.factory_id} onChange={(e) => setForm({ ...form, factory_id: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 text-sm">
                <option value="">Select factory</option>
                {factories.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
              </select>
              <input required type="date" value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 text-sm" />
              <input required type="number" step="0.1" placeholder="Total kilos" value={form.total_kilos}
                onChange={(e) => setForm({ ...form, total_kilos: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 text-sm" />
              <div>
                <select value={form.field_id} onChange={(e) => setForm({ ...form, field_id: e.target.value })}
                  className="w-full border rounded-lg px-3 py-2 text-sm">
                  <option value="">Select field (optional — allocates full amount)</option>
                  {fields.map((f) => <option key={f.id} value={f.id}>{f.name} ({f.acreage} ac)</option>)}
                </select>
                {!editing && form.field_id && (
                  <p className="text-xs text-green-600 mt-1 px-1">
                    Full {form.total_kilos || '0'} kg will be allocated to this field automatically.
                  </p>
                )}
              </div>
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

      {/* Allocate Modal */}
      {allocating && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-lg p-6">
            <h2 className="text-lg font-bold text-green-900 mb-1">Allocate to Fields</h2>
            <p className="text-sm text-gray-500 mb-4">Total: {formatKg(allocating.total_kilos)}</p>
            {error && <div className="mb-3 text-red-600 text-sm">{error}</div>}
            <form onSubmit={handleAllocate} className="space-y-3">
              {allocations.map((a, i) => (
                <div key={i} className="flex gap-2 items-center">
                  <select required value={a.field_id}
                    onChange={(e) => { const n = [...allocations]; n[i].field_id = e.target.value; setAllocations(n); }}
                    className="flex-1 border rounded-lg px-3 py-2 text-sm">
                    <option value="">Select field</option>
                    {fields.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
                  </select>
                  <input required type="number" step="0.1" placeholder="kg" value={a.kilos}
                    onChange={(e) => { const n = [...allocations]; n[i].kilos = e.target.value; setAllocations(n); }}
                    className="w-24 border rounded-lg px-3 py-2 text-sm" />
                  {allocations.length > 1 && (
                    <button type="button" onClick={() => setAllocations(allocations.filter((_, j) => j !== i))} className="text-red-500">✕</button>
                  )}
                </div>
              ))}
              <div className="flex items-center justify-between text-sm">
                <button type="button" onClick={() => setAllocations([...allocations, { field_id: '', kilos: '' }])}
                  className="text-green-600 hover:underline">+ Add field</button>
                <span className={`font-mono ${Math.abs(allocSum - parseFloat(allocating.total_kilos)) < 0.01 ? 'text-green-600' : 'text-red-500'}`}>
                  {allocSum.toFixed(1)} / {parseFloat(allocating.total_kilos).toFixed(1)} kg
                </span>
              </div>
              <div className="flex gap-2 pt-2">
                <button type="submit" className="flex-1 bg-green-600 hover:bg-green-700 text-white py-2 rounded-lg text-sm font-medium">
                  Confirm Allocation
                </button>
                <button type="button" onClick={() => setAllocating(null)} className="flex-1 border py-2 rounded-lg text-sm">Cancel</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
