import React, { useEffect, useState } from 'react';
import { api, formatKES } from '../api';

export default function DeductionTemplates() {
  const [templates, setTemplates] = useState([]);
  const [factories, setFactories] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [filterFactory, setFilterFactory] = useState('');
  const [form, setForm] = useState({ factory_id: '', name: '', default_amount: '', is_fixed: false });
  const [error, setError] = useState('');

  const load = () =>
    Promise.all([
      api.get(`/api/v1/deduction-templates/${filterFactory ? `?factory_id=${filterFactory}` : ''}`).then((r) => setTemplates(r?.data || [])),
      api.get('/api/v1/factories/').then((r) => setFactories(r?.data || [])),
    ]).finally(() => setLoading(false));

  useEffect(() => { load(); }, [filterFactory]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    const res = await api.post('/api/v1/deduction-templates/', {
      ...form,
      default_amount: parseFloat(form.default_amount),
    });
    if (res?.status === 'success') { setShowForm(false); setForm({ factory_id: '', name: '', default_amount: '', is_fixed: false }); load(); }
    else setError(res?.detail || res?.message || 'Failed');
  };

  const handleDelete = async (t) => {
    if (!confirm(`Delete template "${t.name}"?`)) return;
    await api.del(`/api/v1/deduction-templates/${t.id}`);
    load();
  };

  const factoryName = (id) => factories.find((f) => f.id === id)?.name || id;

  if (loading) return <div className="text-green-700 p-8">Loading...</div>;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-green-900">Deduction Templates</h1>
          <p className="text-gray-500 text-sm">Set expected deductions per factory. Used as defaults when a payment arrives.</p>
        </div>
        <button onClick={() => { setShowForm(true); setError(''); }}
          className="bg-green-600 hover:bg-green-700 text-white px-4 py-2 rounded-lg text-sm font-medium">
          + Add Template
        </button>
      </div>

      <div className="bg-green-50 border border-green-200 rounded-lg p-4 text-sm text-green-800">
        <p className="font-semibold mb-1">Why set deduction templates?</p>
        <p>When a factory payment SMS arrives, the parser attempts to extract deductions from the message text. Templates let you pre-define the expected deduction names and amounts per factory — so you can quickly spot if a deduction amount changed without reading the SMS carefully.</p>
      </div>

      <div className="flex gap-2">
        <button onClick={() => setFilterFactory('')}
          className={`px-3 py-1.5 rounded-lg text-sm ${filterFactory === '' ? 'bg-green-700 text-white' : 'bg-white border text-gray-600'}`}>
          All factories
        </button>
        {factories.map((f) => (
          <button key={f.id} onClick={() => setFilterFactory(f.id)}
            className={`px-3 py-1.5 rounded-lg text-sm ${filterFactory === f.id ? 'bg-green-700 text-white' : 'bg-white border text-gray-600'}`}>
            {f.name}
          </button>
        ))}
      </div>

      {templates.length === 0 ? (
        <div className="bg-white rounded-lg shadow p-12 text-center text-gray-400">
          No deduction templates yet. Add expected deductions for each factory.
        </div>
      ) : (
        <div className="bg-white rounded-lg shadow overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-green-50 text-green-900">
              <tr>
                <th className="text-left px-4 py-3">Factory</th>
                <th className="text-left px-4 py-3">Deduction Name</th>
                <th className="text-right px-4 py-3">Default Amount</th>
                <th className="text-left px-4 py-3">Type</th>
                <th className="px-4 py-3"></th>
              </tr>
            </thead>
            <tbody>
              {templates.map((t) => (
                <tr key={t.id} className="border-t hover:bg-gray-50">
                  <td className="px-4 py-3 font-medium">{factoryName(t.factory_id)}</td>
                  <td className="px-4 py-3">{t.name}</td>
                  <td className="px-4 py-3 text-right">{formatKES(t.default_amount)}</td>
                  <td className="px-4 py-3">
                    <span className={`px-2 py-0.5 rounded text-xs ${t.is_fixed ? 'bg-blue-100 text-blue-700' : 'bg-gray-100 text-gray-600'}`}>
                      {t.is_fixed ? 'Fixed' : 'Variable'}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right">
                    <button onClick={() => handleDelete(t)} className="text-red-500 hover:underline text-xs">Delete</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {showForm && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-md p-6">
            <h2 className="text-lg font-bold text-green-900 mb-4">Add Deduction Template</h2>
            {error && <div className="mb-3 text-red-600 text-sm">{error}</div>}
            <form onSubmit={handleSubmit} className="space-y-3">
              <select required value={form.factory_id} onChange={(e) => setForm({ ...form, factory_id: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 text-sm">
                <option value="">Select factory</option>
                {factories.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
              </select>
              <input required placeholder="Deduction name (e.g. Road Levy, Coop Charge)" value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 text-sm" />
              <input required type="number" step="0.01" placeholder="Default amount (KES)" value={form.default_amount}
                onChange={(e) => setForm({ ...form, default_amount: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 text-sm" />
              <label className="flex items-center gap-2 text-sm text-gray-700">
                <input type="checkbox" checked={form.is_fixed} onChange={(e) => setForm({ ...form, is_fixed: e.target.checked })}
                  className="rounded" />
                Fixed amount (same every month)
              </label>
              <div className="flex gap-2 pt-2">
                <button type="submit" className="flex-1 bg-green-600 hover:bg-green-700 text-white py-2 rounded-lg text-sm font-medium">
                  Add Template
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
