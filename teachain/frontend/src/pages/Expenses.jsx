import React, { useEffect, useState } from 'react';
import { api, formatKES, formatDate } from '../api';

const CATEGORIES = ['wages', 'pruning', 'fertilizer', 'other'];
const COLORS = { wages: 'bg-blue-100 text-blue-800', pruning: 'bg-amber-100 text-amber-800', fertilizer: 'bg-green-100 text-green-800', other: 'bg-gray-100 text-gray-600' };
const EMPTY = { category: 'wages', subcategory: '', amount: '', description: '', field_id: '', date: '' };

export default function Expenses() {
  const [expenses, setExpenses] = useState([]);
  const [fields, setFields] = useState([]);
  const [loading, setLoading] = useState(true);
  const [filterCat, setFilterCat] = useState('');
  const [showForm, setShowForm] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY);
  const [error, setError] = useState('');

  const load = (cat = filterCat) => {
    const q = cat ? `?category=${cat}` : '';
    api.get(`/api/v1/expenses/${q}`).then((r) => setExpenses(r?.data || []));
    api.get('/api/v1/fields/').then((r) => setFields(r?.data || [])).finally(() => setLoading(false));
  };

  useEffect(() => { load(); }, [filterCat]);

  const openAdd = () => { setEditing(null); setForm(EMPTY); setError(''); setShowForm(true); };
  const openEdit = (ex) => {
    setEditing(ex);
    setForm({ category: ex.category, subcategory: ex.subcategory || '', amount: ex.amount, description: ex.description || '', field_id: ex.field_id || '', date: ex.date });
    setError('');
    setShowForm(true);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    const body = { ...form, amount: parseFloat(form.amount), field_id: form.field_id || undefined, subcategory: form.subcategory || undefined, description: form.description || undefined };
    const res = editing
      ? await api.put(`/api/v1/expenses/${editing.id}`, body)
      : await api.post('/api/v1/expenses/', body);
    if (res?.status === 'success') { setShowForm(false); load(); }
    else setError(res?.detail || res?.message || 'Failed');
  };

  const handleDelete = async (ex) => {
    if (!confirm('Delete this expense?')) return;
    await api.del(`/api/v1/expenses/${ex.id}`);
    load();
  };

  const total = expenses.reduce((s, e) => s + Number(e.amount), 0);

  if (loading) return <div className="text-green-700 p-8">Loading...</div>;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-green-900">Expenses</h1>
          <p className="text-gray-500 text-sm">Farm operating costs</p>
        </div>
        <button onClick={openAdd} className="bg-green-600 hover:bg-green-700 text-white px-4 py-2 rounded-lg text-sm font-medium">
          + Add Expense
        </button>
      </div>

      <div className="flex gap-2 flex-wrap">
        <button onClick={() => setFilterCat('')}
          className={`px-3 py-1.5 rounded-lg text-sm ${filterCat === '' ? 'bg-green-700 text-white' : 'bg-white border text-gray-600'}`}>
          All ({expenses.length})
        </button>
        {CATEGORIES.map((c) => (
          <button key={c} onClick={() => setFilterCat(c)}
            className={`px-3 py-1.5 rounded-lg text-sm capitalize ${filterCat === c ? 'bg-green-700 text-white' : 'bg-white border text-gray-600'}`}>
            {c}
          </button>
        ))}
      </div>

      {total > 0 && (
        <div className="bg-white rounded-lg shadow p-4 flex items-center justify-between">
          <span className="text-gray-600 text-sm">Total shown</span>
          <span className="font-bold text-red-700 text-lg">{formatKES(total)}</span>
        </div>
      )}

      {expenses.length === 0 ? (
        <div className="bg-white rounded-lg shadow p-12 text-center text-gray-400">No expenses yet.</div>
      ) : (
        <div className="bg-white rounded-lg shadow overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-green-50 text-green-900">
              <tr>
                <th className="text-left px-4 py-3">Date</th>
                <th className="text-left px-4 py-3">Category</th>
                <th className="text-left px-4 py-3">Description</th>
                <th className="text-left px-4 py-3">Field</th>
                <th className="text-right px-4 py-3">Amount</th>
                <th className="px-4 py-3"></th>
              </tr>
            </thead>
            <tbody>
              {expenses.map((ex) => (
                <tr key={ex.id} className="border-t hover:bg-gray-50">
                  <td className="px-4 py-3">{formatDate(ex.date)}</td>
                  <td className="px-4 py-3">
                    <span className={`px-2 py-0.5 rounded text-xs capitalize ${COLORS[ex.category] || COLORS.other}`}>{ex.category}</span>
                    {ex.is_activity_linked && <span className="ml-1 px-1.5 py-0.5 bg-purple-100 text-purple-700 rounded text-xs">linked</span>}
                  </td>
                  <td className="px-4 py-3 text-gray-600">{ex.description || ex.subcategory || '-'}</td>
                  <td className="px-4 py-3 text-gray-500">{fields.find((f) => f.id === ex.field_id)?.name || '-'}</td>
                  <td className="px-4 py-3 text-right font-mono">{formatKES(ex.amount)}</td>
                  <td className="px-4 py-3 text-right space-x-2">
                    <button onClick={() => openEdit(ex)} className="text-blue-600 hover:underline text-xs">Edit</button>
                    <button onClick={() => handleDelete(ex)} className="text-red-500 hover:underline text-xs">Delete</button>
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
            <h2 className="text-lg font-bold text-green-900 mb-4">{editing ? 'Edit Expense' : 'Add Expense'}</h2>
            {error && <div className="mb-3 text-red-600 text-sm">{error}</div>}
            <form onSubmit={handleSubmit} className="space-y-3">
              <select value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 text-sm">
                {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
              <input placeholder="Subcategory (optional)" value={form.subcategory}
                onChange={(e) => setForm({ ...form, subcategory: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 text-sm" />
              <input required type="number" step="0.01" placeholder="Amount (KES)" value={form.amount}
                onChange={(e) => setForm({ ...form, amount: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 text-sm" />
              <select value={form.field_id} onChange={(e) => setForm({ ...form, field_id: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 text-sm">
                <option value="">No specific field</option>
                {fields.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
              </select>
              <input required type="date" value={form.date}
                onChange={(e) => setForm({ ...form, date: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 text-sm" />
              <input placeholder="Description (optional)" value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 text-sm" />
              <div className="flex gap-2 pt-2">
                <button type="submit" className="flex-1 bg-green-600 hover:bg-green-700 text-white py-2 rounded-lg text-sm font-medium">
                  {editing ? 'Save' : 'Add'}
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
