import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api, formatDate } from '../api';

const STATUS_COLORS = {
  active: 'bg-green-100 text-green-800',
  pruned: 'bg-amber-100 text-amber-800',
  resting: 'bg-gray-100 text-gray-600',
};

const EMPTY = { name: '', acreage: '', location: '', status: 'active' };

export default function Fields() {
  const navigate = useNavigate();
  const [fields, setFields] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY);
  const [error, setError] = useState('');

  const load = () =>
    api.get('/api/v1/fields/').then((r) => setFields(r?.data || [])).finally(() => setLoading(false));

  useEffect(() => { load(); }, []);

  const openAdd = () => { setEditing(null); setForm(EMPTY); setError(''); setShowForm(true); };
  const openEdit = (f, e) => { e.stopPropagation(); setEditing(f); setForm({ name: f.name, acreage: f.acreage, location: f.location || '', status: f.status }); setError(''); setShowForm(true); };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    const body = { ...form, acreage: parseFloat(form.acreage) };
    const res = editing
      ? await api.put(`/api/v1/fields/${editing.id}`, body)
      : await api.post('/api/v1/fields/', body);
    if (res?.status === 'success') { setShowForm(false); load(); }
    else setError(res?.detail || res?.message || 'Failed');
  };

  const handleDelete = async (f, e) => {
    e.stopPropagation();
    if (!confirm(`Delete field "${f.name}"?`)) return;
    await api.del(`/api/v1/fields/${f.id}`);
    load();
  };

  if (loading) return <div className="text-green-700 p-8">Loading fields...</div>;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-green-900">Fields</h1>
          <p className="text-gray-500 text-sm">Manage your tea fields</p>
        </div>
        <button onClick={openAdd} className="bg-green-600 hover:bg-green-700 text-white px-4 py-2 rounded-lg text-sm font-medium">
          + Add Field
        </button>
      </div>

      {fields.length === 0 ? (
        <div className="bg-white rounded-lg shadow p-12 text-center text-gray-400">
          No fields yet. Add your first field to get started.
        </div>
      ) : (
        <div className="bg-white rounded-lg shadow overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-green-50 text-green-900">
              <tr>
                <th className="text-left px-4 py-3">Name</th>
                <th className="text-left px-4 py-3">Acreage</th>
                <th className="text-left px-4 py-3">Location</th>
                <th className="text-left px-4 py-3">Status</th>
                <th className="px-4 py-3"></th>
              </tr>
            </thead>
            <tbody>
              {fields.map((f) => (
                <tr key={f.id} onClick={() => navigate(`/fields/${f.id}`)}
                  className="border-t hover:bg-green-50 cursor-pointer transition-colors">
                  <td className="px-4 py-3 font-medium text-green-900">{f.name}</td>
                  <td className="px-4 py-3">{parseFloat(f.acreage).toFixed(3)} ac</td>
                  <td className="px-4 py-3 text-gray-500">{f.location || '-'}</td>
                  <td className="px-4 py-3">
                    <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${STATUS_COLORS[f.status] || STATUS_COLORS.active}`}>
                      {f.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right space-x-2">
                    <button onClick={(e) => openEdit(f, e)} className="text-blue-600 hover:underline">Edit</button>
                    <button onClick={(e) => handleDelete(f, e)} className="text-red-500 hover:underline">Delete</button>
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
            <h2 className="text-lg font-bold text-green-900 mb-4">{editing ? 'Edit Field' : 'Add Field'}</h2>
            {error && <div className="mb-3 text-red-600 text-sm">{error}</div>}
            <form onSubmit={handleSubmit} className="space-y-3">
              <input required placeholder="Field name" value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 text-sm" />
              <input required type="number" step="0.001" placeholder="Acreage (acres)" value={form.acreage}
                onChange={(e) => setForm({ ...form, acreage: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 text-sm" />
              <input placeholder="Location (optional)" value={form.location}
                onChange={(e) => setForm({ ...form, location: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 text-sm" />
              <select value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 text-sm">
                <option value="active">Active</option>
                <option value="pruned">Pruned</option>
                <option value="resting">Resting</option>
              </select>
              <div className="flex gap-2 pt-2">
                <button type="submit" className="flex-1 bg-green-600 hover:bg-green-700 text-white py-2 rounded-lg text-sm font-medium">
                  {editing ? 'Save Changes' : 'Add Field'}
                </button>
                <button type="button" onClick={() => setShowForm(false)} className="flex-1 border py-2 rounded-lg text-sm">
                  Cancel
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
