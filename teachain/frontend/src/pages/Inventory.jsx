import React, { useEffect, useState, useRef } from 'react';
import { api, formatKES, formatDate, formatKg } from '../api';

const TYPES = ['fertilizer', 'chemical', 'seed', 'tool', 'other'];

const KNOWN_FERTILIZERS = [
  { name: 'NPK 26:5:5', formulation: '26:5:5', n: 26, p: 5, k: 5, s: 0 },
  { name: 'NPK 20:10:10', formulation: '20:10:10', n: 20, p: 10, k: 10, s: 0 },
  { name: 'NPK 17:17:17', formulation: '17:17:17', n: 17, p: 17, k: 17, s: 0 },
  { name: 'CAN', formulation: '26:0:0', n: 26, p: 0, k: 0, s: 0 },
  { name: 'Urea', formulation: '46:0:0', n: 46, p: 0, k: 0, s: 0 },
  { name: 'DAP', formulation: '18:46:0', n: 18, p: 46, k: 0, s: 0 },
  { name: 'Sulphate of Ammonia', formulation: '21:0:0:24S', n: 21, p: 0, k: 0, s: 24 },
  { name: 'MOP', formulation: '0:0:60', n: 0, p: 0, k: 60, s: 0 },
];

const EMPTY = {
  item_type: 'fertilizer', item_name: '', quantity: '', unit: 'kg',
  cost: '', purchase_date: '',
  nutrient_n_pct: '', nutrient_p_pct: '', nutrient_k_pct: '', nutrient_s_pct: '',
};

function NutrientBadge({ label, value, color }) {
  if (value == null || value === '') return null;
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-medium ${color}`}>
      {label}: {value}%
    </span>
  );
}

export default function Inventory() {
  const [items, setItems] = useState([]);
  const [fields, setFields] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY);
  const [suggestions, setSuggestions] = useState([]);
  const [showSuggestions, setShowSuggestions] = useState(false);
  const suggestRef = useRef(null);
  const [allocating, setAllocating] = useState(null);
  const [allocForm, setAllocForm] = useState({ field_id: '', quantity: '', date: '' });
  const [adjusting, setAdjusting] = useState(null);
  const [adjustAmount, setAdjustAmount] = useState('');
  const [history, setHistory] = useState(null);
  const [error, setError] = useState('');

  const load = () =>
    Promise.all([
      api.get('/api/v1/inventory/').then((r) => setItems(r?.data || [])),
      api.get('/api/v1/fields/').then((r) => setFields(r?.data || [])),
    ]).finally(() => setLoading(false));

  useEffect(() => { load(); }, []);

  // Close suggestion dropdown on outside click
  useEffect(() => {
    const handler = (e) => {
      if (suggestRef.current && !suggestRef.current.contains(e.target)) {
        setShowSuggestions(false);
      }
    };
    document.addEventListener('mousedown', handler);
    return () => document.removeEventListener('mousedown', handler);
  }, []);

  const handleItemNameChange = (val) => {
    setForm((f) => ({ ...f, item_name: val }));
    if (form.item_type === 'fertilizer' && val.length >= 1) {
      const lower = val.toLowerCase();
      const matches = KNOWN_FERTILIZERS.filter((f) =>
        f.name.toLowerCase().includes(lower) || f.formulation.toLowerCase().includes(lower)
      );
      setSuggestions(matches);
      setShowSuggestions(matches.length > 0);
    } else {
      setShowSuggestions(false);
    }
  };

  const selectFertilizer = (fert) => {
    setForm((f) => ({
      ...f,
      item_name: fert.name,
      nutrient_n_pct: String(fert.n),
      nutrient_p_pct: String(fert.p),
      nutrient_k_pct: String(fert.k),
      nutrient_s_pct: String(fert.s),
    }));
    setShowSuggestions(false);
  };

  const openAdd = () => { setEditing(null); setForm(EMPTY); setError(''); setShowForm(true); };
  const openEdit = (item) => {
    setEditing(item);
    setForm({
      item_type: item.item_type || 'other',
      item_name: item.item_name,
      quantity: item.quantity,
      unit: item.unit,
      cost: item.cost,
      purchase_date: item.purchase_date,
      nutrient_n_pct: item.nutrient_n_pct != null ? String(item.nutrient_n_pct) : '',
      nutrient_p_pct: item.nutrient_p_pct != null ? String(item.nutrient_p_pct) : '',
      nutrient_k_pct: item.nutrient_k_pct != null ? String(item.nutrient_k_pct) : '',
      nutrient_s_pct: item.nutrient_s_pct != null ? String(item.nutrient_s_pct) : '',
    });
    setError('');
    setShowForm(true);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    const body = {
      ...form,
      quantity: parseFloat(form.quantity),
      cost: parseFloat(form.cost),
      nutrient_n_pct: form.nutrient_n_pct !== '' ? parseFloat(form.nutrient_n_pct) : null,
      nutrient_p_pct: form.nutrient_p_pct !== '' ? parseFloat(form.nutrient_p_pct) : null,
      nutrient_k_pct: form.nutrient_k_pct !== '' ? parseFloat(form.nutrient_k_pct) : null,
      nutrient_s_pct: form.nutrient_s_pct !== '' ? parseFloat(form.nutrient_s_pct) : null,
    };
    const res = editing
      ? await api.put(`/api/v1/inventory/${editing.id}`, body)
      : await api.post('/api/v1/inventory/', body);
    if (res?.status === 'success') { setShowForm(false); load(); }
    else setError(res?.detail || res?.message || 'Failed');
  };

  const handleDelete = async (item) => {
    if (!confirm(`Delete "${item.item_name}"?`)) return;
    await api.del(`/api/v1/inventory/${item.id}`);
    load();
  };

  const handleAllocate = async (e) => {
    e.preventDefault();
    setError('');
    const res = await api.post(`/api/v1/inventory/${allocating.id}/allocate`, {
      field_id: allocForm.field_id,
      quantity: parseFloat(allocForm.quantity),
      date: allocForm.date,
    });
    if (res?.status === 'success') { setAllocating(null); load(); }
    else setError(res?.detail || res?.message || 'Allocation failed');
  };

  const handleAdjust = async (e) => {
    e.preventDefault();
    setError('');
    const res = await api.patch(`/api/v1/inventory/${adjusting.id}/adjust`, {
      amount: parseFloat(adjustAmount),
    });
    if (res?.status === 'success') { setAdjusting(null); setAdjustAmount(''); load(); }
    else setError(res?.detail || res?.message || 'Adjustment failed');
  };

  const loadHistory = async (item) => {
    const res = await api.get(`/api/v1/inventory/${item.id}/history`);
    setHistory({ item, records: res?.data || [] });
  };

  // Compute N applied for allocate modal preview
  const allocNPreview = (() => {
    if (!allocating || allocating.item_type !== 'fertilizer') return null;
    const qty = parseFloat(allocForm.quantity);
    if (!qty || !allocating.nutrient_n_pct) return null;
    const nApplied = qty * (allocating.nutrient_n_pct / 100);
    const field = fields.find((f) => f.id === allocForm.field_id);
    const acreage = field?.acreage ? parseFloat(field.acreage) : null;
    const nPerAcre = acreage ? nApplied / acreage : null;
    return { nApplied, nPerAcre, acreage };
  })();

  const typeBadgeColor = (t) => ({
    fertilizer: 'bg-green-100 text-green-800',
    chemical: 'bg-yellow-100 text-yellow-800',
    seed: 'bg-blue-100 text-blue-800',
    tool: 'bg-gray-100 text-gray-700',
    other: 'bg-gray-100 text-gray-600',
  }[t] || 'bg-gray-100 text-gray-600');

  if (loading) return <div className="text-green-700 p-8">Loading...</div>;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-green-900">Inventory</h1>
          <p className="text-gray-500 text-sm">Farm inputs: fertilizer, chemicals, seeds, tools</p>
        </div>
        <button onClick={openAdd} className="bg-green-600 hover:bg-green-700 text-white px-4 py-2 rounded-lg text-sm font-medium">
          + Add Purchase
        </button>
      </div>

      {items.length === 0 ? (
        <div className="bg-white rounded-lg shadow p-12 text-center text-gray-400">No inventory items yet.</div>
      ) : (
        <div className="bg-white rounded-lg shadow overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-green-50 text-green-900">
              <tr>
                <th className="text-left px-4 py-3">Item</th>
                <th className="text-left px-4 py-3">Type</th>
                <th className="text-left px-4 py-3">Nutrients</th>
                <th className="text-right px-4 py-3">Qty</th>
                <th className="text-left px-4 py-3">Remaining</th>
                <th className="text-right px-4 py-3">Cost</th>
                <th className="text-left px-4 py-3">Date</th>
                <th className="px-4 py-3"></th>
              </tr>
            </thead>
            <tbody>
              {items.map((item) => {
                const pct = item.quantity > 0 ? (item.remaining_qty / item.quantity) * 100 : 0;
                const stockColor = pct > 50 ? 'bg-green-500' : pct > 20 ? 'bg-amber-500' : 'bg-red-500';
                return (
                  <tr key={item.id} className="border-t hover:bg-gray-50">
                    <td className="px-4 py-3 font-medium">{item.item_name}</td>
                    <td className="px-4 py-3">
                      <span className={`px-2 py-0.5 rounded text-xs capitalize ${typeBadgeColor(item.item_type)}`}>
                        {item.item_type}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      {item.item_type === 'fertilizer' && (
                        <div className="flex flex-wrap gap-1">
                          <NutrientBadge label="N" value={item.nutrient_n_pct} color="bg-blue-100 text-blue-800" />
                          <NutrientBadge label="P" value={item.nutrient_p_pct} color="bg-orange-100 text-orange-800" />
                          <NutrientBadge label="K" value={item.nutrient_k_pct} color="bg-purple-100 text-purple-800" />
                          {item.nutrient_s_pct > 0 && (
                            <NutrientBadge label="S" value={item.nutrient_s_pct} color="bg-gray-100 text-gray-700" />
                          )}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3 text-right">{item.quantity} {item.unit}</td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2">
                        <div className="w-20 bg-gray-200 rounded-full h-2">
                          <div className={`h-2 rounded-full ${stockColor}`} style={{ width: `${Math.min(100, pct)}%` }} />
                        </div>
                        <span className="text-xs text-gray-500 whitespace-nowrap">
                          {item.remaining_qty} {item.unit}
                        </span>
                      </div>
                      {item.low_stock && <span className="text-xs text-red-600 font-medium">Low stock</span>}
                    </td>
                    <td className="px-4 py-3 text-right">{formatKES(item.cost)}</td>
                    <td className="px-4 py-3 text-gray-500">{formatDate(item.purchase_date)}</td>
                    <td className="px-4 py-3 text-right space-x-1 whitespace-nowrap">
                      <button onClick={() => { setAllocating(item); setAllocForm({ field_id: '', quantity: '', date: '' }); setError(''); }}
                        className="text-green-600 hover:underline text-xs">Allocate</button>
                      <button onClick={() => { setAdjusting(item); setAdjustAmount(''); setError(''); }}
                        className="text-amber-600 hover:underline text-xs">Adjust</button>
                      <button onClick={() => loadHistory(item)} className="text-blue-600 hover:underline text-xs">History</button>
                      <button onClick={() => openEdit(item)} className="text-gray-500 hover:underline text-xs">Edit</button>
                      <button onClick={() => handleDelete(item)} className="text-red-500 hover:underline text-xs">Delete</button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {/* Add/Edit Modal */}
      {showForm && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-md p-6 max-h-[90vh] overflow-y-auto">
            <h2 className="text-lg font-bold text-green-900 mb-4">{editing ? 'Edit Item' : 'Add Purchase'}</h2>
            {error && <div className="mb-3 text-red-600 text-sm">{error}</div>}
            <form onSubmit={handleSubmit} className="space-y-3">
              {/* Type selector */}
              <select value={form.item_type}
                onChange={(e) => setForm({ ...form, item_type: e.target.value, item_name: '', nutrient_n_pct: '', nutrient_p_pct: '', nutrient_k_pct: '', nutrient_s_pct: '' })}
                className="w-full border rounded-lg px-3 py-2 text-sm">
                {TYPES.map((t) => <option key={t} value={t}>{t.charAt(0).toUpperCase() + t.slice(1)}</option>)}
              </select>

              {/* Item name with fertilizer autocomplete */}
              <div className="relative" ref={suggestRef}>
                <input required placeholder={form.item_type === 'fertilizer' ? 'e.g. CAN, Urea, NPK 26:5:5' : 'Item name'}
                  value={form.item_name}
                  onChange={(e) => handleItemNameChange(e.target.value)}
                  onFocus={() => form.item_type === 'fertilizer' && form.item_name && setShowSuggestions(suggestions.length > 0)}
                  className="w-full border rounded-lg px-3 py-2 text-sm" />
                {showSuggestions && (
                  <div className="absolute z-10 left-0 right-0 bg-white border rounded-lg shadow-lg mt-1 max-h-48 overflow-y-auto">
                    {suggestions.map((fert) => (
                      <button key={fert.name} type="button"
                        onClick={() => selectFertilizer(fert)}
                        className="w-full text-left px-3 py-2 hover:bg-green-50 text-sm flex items-center justify-between">
                        <span className="font-medium">{fert.name}</span>
                        <span className="text-xs text-gray-500">{fert.formulation}</span>
                      </button>
                    ))}
                  </div>
                )}
              </div>

              {/* Nutrient fields for fertilizer */}
              {form.item_type === 'fertilizer' && (
                <div className="border rounded-lg p-3 bg-green-50 space-y-2">
                  <p className="text-xs text-green-800 font-medium">Nutrient Content (%)</p>
                  {(form.nutrient_n_pct || form.nutrient_p_pct || form.nutrient_k_pct || form.nutrient_s_pct) && (
                    <div className="flex gap-1 flex-wrap mb-1">
                      <NutrientBadge label="N" value={form.nutrient_n_pct} color="bg-blue-100 text-blue-800" />
                      <NutrientBadge label="P" value={form.nutrient_p_pct} color="bg-orange-100 text-orange-800" />
                      <NutrientBadge label="K" value={form.nutrient_k_pct} color="bg-purple-100 text-purple-800" />
                      <NutrientBadge label="S" value={form.nutrient_s_pct} color="bg-gray-100 text-gray-700" />
                    </div>
                  )}
                  <div className="grid grid-cols-4 gap-2">
                    {[
                      { key: 'nutrient_n_pct', label: 'N%' },
                      { key: 'nutrient_p_pct', label: 'P%' },
                      { key: 'nutrient_k_pct', label: 'K%' },
                      { key: 'nutrient_s_pct', label: 'S%' },
                    ].map(({ key, label }) => (
                      <div key={key}>
                        <label className="text-xs text-gray-600">{label}</label>
                        <input type="number" step="0.1" min="0" max="100" placeholder="0"
                          value={form[key]}
                          onChange={(e) => setForm({ ...form, [key]: e.target.value })}
                          className="w-full border rounded px-2 py-1 text-xs" />
                      </div>
                    ))}
                  </div>
                  <p className="text-xs text-gray-400">Auto-filled for known products. Edit manually if needed.</p>
                </div>
              )}

              <div className="flex gap-2">
                <input required type="number" step="0.01" placeholder="Quantity" value={form.quantity}
                  onChange={(e) => setForm({ ...form, quantity: e.target.value })}
                  className="flex-1 border rounded-lg px-3 py-2 text-sm" />
                <input required placeholder="Unit (kg/L/pcs)" value={form.unit}
                  onChange={(e) => setForm({ ...form, unit: e.target.value })}
                  className="w-24 border rounded-lg px-3 py-2 text-sm" />
              </div>
              <input required type="number" step="0.01" placeholder="Total cost (KES)" value={form.cost}
                onChange={(e) => setForm({ ...form, cost: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 text-sm" />
              <input required type="date" value={form.purchase_date}
                onChange={(e) => setForm({ ...form, purchase_date: e.target.value })}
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

      {/* Allocate Modal */}
      {allocating && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-md p-6">
            <h2 className="text-lg font-bold text-green-900 mb-1">Allocate to Field</h2>
            <p className="text-sm text-gray-500 mb-4">{allocating.item_name} — {allocating.remaining_qty} {allocating.unit} remaining</p>
            {allocating.item_type === 'fertilizer' && allocating.nutrient_n_pct && (
              <div className="flex gap-1 mb-3 flex-wrap">
                <NutrientBadge label="N" value={allocating.nutrient_n_pct} color="bg-blue-100 text-blue-800" />
                <NutrientBadge label="P" value={allocating.nutrient_p_pct} color="bg-orange-100 text-orange-800" />
                <NutrientBadge label="K" value={allocating.nutrient_k_pct} color="bg-purple-100 text-purple-800" />
                {allocating.nutrient_s_pct > 0 && (
                  <NutrientBadge label="S" value={allocating.nutrient_s_pct} color="bg-gray-100 text-gray-700" />
                )}
              </div>
            )}
            {error && <div className="mb-3 text-red-600 text-sm">{error}</div>}
            <form onSubmit={handleAllocate} className="space-y-3">
              <select required value={allocForm.field_id} onChange={(e) => setAllocForm({ ...allocForm, field_id: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 text-sm">
                <option value="">Select field</option>
                {fields.map((f) => <option key={f.id} value={f.id}>{f.name} ({f.acreage} ac)</option>)}
              </select>
              <input required type="number" step="0.01" placeholder={`Quantity (${allocating.unit})`} value={allocForm.quantity}
                onChange={(e) => setAllocForm({ ...allocForm, quantity: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 text-sm" />
              <input required type="date" value={allocForm.date}
                onChange={(e) => setAllocForm({ ...allocForm, date: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 text-sm" />

              {/* N applied preview for fertilizers */}
              {allocNPreview && (
                <div className="bg-blue-50 border border-blue-200 rounded-lg p-3 text-sm space-y-1">
                  <p className="font-medium text-blue-900">Nitrogen Application</p>
                  <div className="flex justify-between text-blue-800">
                    <span>N applied:</span>
                    <span className="font-medium">{allocNPreview.nApplied.toFixed(2)} kg</span>
                  </div>
                  {allocNPreview.nPerAcre != null && (
                    <div className="flex justify-between text-blue-800">
                      <span>N per acre ({allocNPreview.acreage} ac):</span>
                      <span className="font-medium">{allocNPreview.nPerAcre.toFixed(2)} kg/acre</span>
                    </div>
                  )}
                </div>
              )}

              <div className="flex gap-2 pt-2">
                <button type="submit" className="flex-1 bg-green-600 hover:bg-green-700 text-white py-2 rounded-lg text-sm font-medium">
                  Allocate
                </button>
                <button type="button" onClick={() => setAllocating(null)} className="flex-1 border py-2 rounded-lg text-sm">Cancel</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Adjust Stock Modal */}
      {adjusting && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-sm p-6">
            <h2 className="text-lg font-bold text-green-900 mb-1">Adjust Stock</h2>
            <p className="text-sm text-gray-500 mb-1">{adjusting.item_name}</p>
            <p className="text-sm text-gray-600 mb-4">
              Current remaining: <span className="font-semibold">{adjusting.remaining_qty} {adjusting.unit}</span>
            </p>
            <div className="bg-amber-50 border border-amber-200 rounded-lg p-3 text-xs text-amber-800 mb-4">
              Use this to top up stock before recording historical allocations. Enter a positive number to add stock, negative to remove.
            </div>
            {error && <div className="mb-3 text-red-600 text-sm">{error}</div>}
            <form onSubmit={handleAdjust} className="space-y-3">
              <div>
                <label className="text-xs text-gray-600 mb-1 block">Amount to add ({adjusting.unit})</label>
                <input required type="number" step="0.01" placeholder={`e.g. 50 to add 50 ${adjusting.unit}`}
                  value={adjustAmount}
                  onChange={(e) => setAdjustAmount(e.target.value)}
                  className="w-full border rounded-lg px-3 py-2 text-sm" />
              </div>
              {adjustAmount && (
                <p className="text-xs text-gray-500">
                  New remaining: <span className="font-semibold text-green-700">
                    {(parseFloat(adjusting.remaining_qty) + (parseFloat(adjustAmount) || 0)).toFixed(2)} {adjusting.unit}
                  </span>
                </p>
              )}
              <div className="flex gap-2 pt-2">
                <button type="submit" className="flex-1 bg-amber-600 hover:bg-amber-700 text-white py-2 rounded-lg text-sm font-medium">
                  Apply Adjustment
                </button>
                <button type="button" onClick={() => setAdjusting(null)} className="flex-1 border py-2 rounded-lg text-sm">Cancel</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* History Modal */}
      {history && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-lg p-6">
            <div className="flex justify-between items-center mb-4">
              <h2 className="text-lg font-bold text-green-900">{history.item.item_name} — Allocations</h2>
              <button onClick={() => setHistory(null)} className="text-gray-400 hover:text-gray-600">✕</button>
            </div>
            {history.records.length === 0 ? (
              <p className="text-gray-400 text-sm text-center py-8">No allocations yet.</p>
            ) : (
              <table className="w-full text-sm">
                <thead className="bg-gray-50"><tr>
                  <th className="text-left px-3 py-2">Date</th>
                  <th className="text-left px-3 py-2">Field</th>
                  <th className="text-right px-3 py-2">Qty</th>
                  {history.item.item_type === 'fertilizer' && history.records.some((r) => r.n_applied_kg) && (
                    <th className="text-right px-3 py-2">N Applied</th>
                  )}
                  <th className="text-right px-3 py-2">Cost</th>
                </tr></thead>
                <tbody>
                  {history.records.map((r) => (
                    <tr key={r.id} className="border-t">
                      <td className="px-3 py-2">{formatDate(r.date)}</td>
                      <td className="px-3 py-2">{r.field_name || '-'}</td>
                      <td className="px-3 py-2 text-right">{r.quantity} {history.item.unit}</td>
                      {history.item.item_type === 'fertilizer' && history.records.some((rec) => rec.n_applied_kg) && (
                        <td className="px-3 py-2 text-right text-blue-700">
                          {r.n_applied_kg != null ? `${Number(r.n_applied_kg).toFixed(1)} kg N` : '-'}
                        </td>
                      )}
                      <td className="px-3 py-2 text-right">{formatKES(r.cost_attributed)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
