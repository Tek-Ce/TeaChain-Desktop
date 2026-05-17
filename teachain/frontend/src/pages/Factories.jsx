import React, { useEffect, useState } from 'react';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts';
import { api } from '../api';

const EMPTY = { name: '', sms_sender_number: '', location: '' };

export default function Factories() {
  const [factories, setFactories] = useState([]);
  const [comparison, setComparison] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY);
  const [error, setError] = useState('');

  const load = () =>
    Promise.all([
      api.get('/api/v1/factories/').then((r) => setFactories(r?.data || [])),
      api.get('/api/v1/payments/factory-comparison').then((r) => setComparison(r?.data || [])),
    ]).finally(() => setLoading(false));

  useEffect(() => { load(); }, []);

  const openAdd = () => { setEditing(null); setForm(EMPTY); setError(''); setShowForm(true); };
  const openEdit = (f) => { setEditing(f); setForm({ name: f.name, sms_sender_number: f.sms_sender_number, location: f.location || '' }); setError(''); setShowForm(true); };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    const res = editing
      ? await api.put(`/api/v1/factories/${editing.id}`, form)
      : await api.post('/api/v1/factories/', form);
    if (res?.status === 'success') { setShowForm(false); load(); }
    else setError(res?.detail || res?.message || 'Failed');
  };

  const handleDelete = async (f) => {
    if (!confirm(`Delete factory "${f.name}"?`)) return;
    await api.del(`/api/v1/factories/${f.id}`);
    load();
  };

  if (loading) return <div className="text-green-700 p-8">Loading...</div>;

  const chartData = comparison.map((c) => ({
    name: c.factory_name,
    deduction_pct: Number((c.deduction_ratio || 0) * 100).toFixed(1),
  }));

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-green-900">Factories</h1>
          <p className="text-gray-500 text-sm">Tea buying factories you deliver to</p>
        </div>
        <button onClick={openAdd} className="bg-green-600 hover:bg-green-700 text-white px-4 py-2 rounded-lg text-sm font-medium">
          + Add Factory
        </button>
      </div>

      {factories.length === 0 ? (
        <div className="bg-white rounded-lg shadow p-12 text-center text-gray-400">
          No factories yet. Add the factory you deliver to.
        </div>
      ) : (
        <div className="bg-white rounded-lg shadow overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-green-50 text-green-900">
              <tr>
                <th className="text-left px-4 py-3">Name</th>
                <th className="text-left px-4 py-3">SMS Number</th>
                <th className="text-left px-4 py-3">Location</th>
                <th className="px-4 py-3"></th>
              </tr>
            </thead>
            <tbody>
              {factories.map((f) => (
                <tr key={f.id} className="border-t hover:bg-gray-50">
                  <td className="px-4 py-3 font-medium">{f.name}</td>
                  <td className="px-4 py-3 text-gray-500 font-mono text-xs">{f.sms_sender_number}</td>
                  <td className="px-4 py-3 text-gray-500">{f.location || '-'}</td>
                  <td className="px-4 py-3 text-right space-x-2">
                    <button onClick={() => openEdit(f)} className="text-blue-600 hover:underline">Edit</button>
                    <button onClick={() => handleDelete(f)} className="text-red-500 hover:underline">Delete</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {chartData.length > 0 && (
        <div className="bg-white rounded-lg shadow p-4">
          <h2 className="font-semibold text-gray-700 mb-4">Deduction Rate by Factory (%)</h2>
          <ResponsiveContainer width="100%" height={200}>
            <BarChart data={chartData} layout="vertical">
              <XAxis type="number" tick={{ fontSize: 11 }} unit="%" />
              <YAxis type="category" dataKey="name" tick={{ fontSize: 11 }} width={120} />
              <Tooltip formatter={(v) => [`${v}%`, 'Deduction rate']} />
              <Bar dataKey="deduction_pct" fill="#EF5350" />
            </BarChart>
          </ResponsiveContainer>
          <p className="text-xs text-gray-400 mt-2">Based on confirmed payments. Lower is better.</p>
        </div>
      )}

      {showForm && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-md p-6">
            <h2 className="text-lg font-bold text-green-900 mb-4">{editing ? 'Edit Factory' : 'Add Factory'}</h2>
            {error && <div className="mb-3 text-red-600 text-sm">{error}</div>}
            <form onSubmit={handleSubmit} className="space-y-3">
              <input required placeholder="Factory name" value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 text-sm" />
              <input required placeholder="SMS sender number (e.g. KAPCHORUA)" value={form.sms_sender_number}
                onChange={(e) => setForm({ ...form, sms_sender_number: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 text-sm" />
              <input placeholder="Location (optional)" value={form.location}
                onChange={(e) => setForm({ ...form, location: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 text-sm" />
              <div className="flex gap-2 pt-2">
                <button type="submit" className="flex-1 bg-green-600 hover:bg-green-700 text-white py-2 rounded-lg text-sm font-medium">
                  {editing ? 'Save' : 'Add Factory'}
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
