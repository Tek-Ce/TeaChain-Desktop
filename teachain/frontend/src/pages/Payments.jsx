import React, { useEffect, useState } from 'react';
import { api, formatKES, formatDate } from '../api';

const FREQ_LABELS = { annual: 'Annual', semi_annual: 'Semi-Annual', quarterly: 'Quarterly' };
const FREQ_DESC = {
  annual:     'Bonus declared once per year (Jan–Dec)',
  semi_annual:'Bonus declared twice per year (H1 / H2)',
  quarterly:  'Bonus declared four times per year (Q1–Q4)',
};

export default function Payments() {
  const [payments,  setPayments]  = useState([]);
  const [factories, setFactories] = useState([]);
  const [bonuses,   setBonuses]   = useState([]);
  const [policies,  setPolicies]  = useState([]);
  const [summary,   setSummary]   = useState(null);
  const [loading,   setLoading]   = useState(true);
  const [tab,       setTab]       = useState('pending');

  // Payment form
  const [showPayForm, setShowPayForm] = useState(false);
  const [editing,     setEditing]     = useState(null);
  const [payForm,     setPayForm]     = useState({ factory_id: '', month: '', gross_pay: '', net_pay: '', status: 'pending' });
  const [payError,    setPayError]    = useState('');

  // Bonus record form
  const [showBonusForm, setShowBonusForm] = useState(false);
  const [bonusFactoryId, setBonusFactoryId] = useState('');
  const [bonusYear, setBonusYear] = useState(new Date().getFullYear());
  const [bonusPeriods, setBonusPeriods] = useState([]); // [{start,end,label,price,notes,include}]
  const [bonusError, setBonusError] = useState('');

  // Policy form
  const [showPolicyForm, setShowPolicyForm] = useState(false);
  const [policyForm, setPolicyForm] = useState({ factory_id: '', frequency: 'annual', notes: '' });
  const [policyError, setPolicyError] = useState('');

  const load = async () => {
    await Promise.all([
      api.get('/api/v1/payments/').then(r => setPayments(r?.data || [])),
      api.get('/api/v1/factories/').then(r => setFactories(r?.data || [])),
      api.get('/api/v1/bonus/').then(r => setBonuses(r?.data || [])),
      api.get('/api/v1/bonus/policies').then(r => setPolicies(r?.data || [])),
      api.get('/api/v1/bonus/summary').then(r => setSummary(r?.data || null)),
    ]);
    setLoading(false);
  };

  useEffect(() => { load(); }, []);

  const pending   = payments.filter(p => p.status === 'pending');
  const confirmed = payments.filter(p => p.status === 'confirmed');
  const pendingBonus   = bonuses.filter(b => b.status === 'pending');
  const confirmedBonus = bonuses.filter(b => b.status === 'confirmed');
  const factoryName = id => factories.find(f => f.id === id)?.name || '-';

  // ── Payment handlers ────────────────────────────────────────────────────────
  const handleApprove = async p => {
    await api.put(`/api/v1/payments/${p.id}/approve`, {});
    load();
  };
  const handleDeletePayment = async p => {
    if (!confirm('Delete this payment?')) return;
    await api.del(`/api/v1/payments/${p.id}`);
    load();
  };
  const openAddPay = () => {
    setEditing(null);
    setPayForm({ factory_id: '', month: '', gross_pay: '', net_pay: '', status: 'pending' });
    setPayError('');
    setShowPayForm(true);
  };
  const openEditPay = p => {
    setEditing(p);
    setPayForm({ factory_id: p.factory_id, month: p.month?.slice(0, 7) || '', gross_pay: p.gross_pay, net_pay: p.net_pay, status: p.status });
    setPayError('');
    setShowPayForm(true);
  };
  const handlePaySubmit = async e => {
    e.preventDefault(); setPayError('');
    const body = { ...payForm, month: payForm.month + '-01', gross_pay: parseFloat(payForm.gross_pay), net_pay: parseFloat(payForm.net_pay) };
    const res = editing ? await api.put(`/api/v1/payments/${editing.id}`, body) : await api.post('/api/v1/payments/', body);
    if (res?.status === 'success') { setShowPayForm(false); load(); }
    else setPayError(res?.detail || res?.message || 'Failed');
  };

  // ── Bonus handlers ──────────────────────────────────────────────────────────
  const handleConfirmBonus = async b => {
    await api.put(`/api/v1/bonus/${b.id}/confirm`, {});
    load();
  };
  const handleDeleteBonus = async b => {
    if (!confirm('Delete this bonus record?')) return;
    await api.del(`/api/v1/bonus/${b.id}`);
    load();
  };

  const openBonusForm = () => {
    setBonusFactoryId(''); setBonusYear(new Date().getFullYear());
    setBonusPeriods([]); setBonusError('');
    setShowBonusForm(true);
  };

  // Load periods whenever factory or year changes
  const loadBonusPeriods = async (factoryId, year) => {
    if (!factoryId) { setBonusPeriods([]); return; }
    const res = await api.get(`/api/v1/bonus/suggest-periods?factory_id=${factoryId}&year=${year}`);
    const raw = res?.data?.periods || [];
    setBonusPeriods(raw.map(p => ({ ...p, price: '', notes: '', include: false })));
  };

  const handleBonusFactoryChange = async factoryId => {
    setBonusFactoryId(factoryId);
    await loadBonusPeriods(factoryId, bonusYear);
  };

  const handleBonusYearChange = async year => {
    setBonusYear(year);
    await loadBonusPeriods(bonusFactoryId, year);
  };

  const updatePeriodRow = (idx, field, value) => {
    setBonusPeriods(ps => ps.map((p, i) => i === idx ? { ...p, [field]: value } : p));
  };

  const handleBonusSubmit = async e => {
    e.preventDefault(); setBonusError('');
    const selected = bonusPeriods.filter(p => p.include && p.price);
    if (selected.length === 0) {
      setBonusError('Select at least one period and enter its bonus price'); return;
    }
    let lastErr = null;
    for (const p of selected) {
      const res = await api.post('/api/v1/bonus/', {
        factory_id: bonusFactoryId,
        period_start: p.start,
        period_end: p.end,
        bonus_price_per_kg: parseFloat(p.price),
        notes: p.notes || null,
      });
      if (res?.status !== 'success') { lastErr = res?.detail || res?.message || 'Failed'; }
    }
    if (lastErr) setBonusError(lastErr);
    else { setShowBonusForm(false); load(); }
  };

  // ── Policy handlers ─────────────────────────────────────────────────────────
  const handlePolicySubmit = async e => {
    e.preventDefault(); setPolicyError('');
    const res = await api.post('/api/v1/bonus/policies', policyForm);
    if (res?.status === 'success') { setShowPolicyForm(false); load(); }
    else setPolicyError(res?.detail || res?.message || 'Failed');
  };
  const handleDeletePolicy = async p => {
    if (!confirm(`Remove bonus policy for ${p.factory_name}?`)) return;
    await api.del(`/api/v1/bonus/policies/${p.id}`);
    load();
  };

  if (loading) return <div className="text-green-700 p-8">Loading...</div>;

  const TABS = [
    { id: 'pending',   label: `Pending (${pending.length})` },
    { id: 'confirmed', label: `Confirmed (${confirmed.length})` },
    { id: 'bonus',     label: `Bonus (${bonuses.length})` },
    { id: 'policy',    label: 'Bonus Policy' },
  ];

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between flex-wrap gap-2">
        <div>
          <h1 className="text-2xl font-bold text-green-900">Payments & Bonuses</h1>
          <p className="text-gray-500 text-sm">Factory payments, deductions, and auction bonus tracking</p>
        </div>
        <div className="flex gap-2">
          {tab === 'bonus' && (
            <button onClick={openBonusForm}
              className="bg-amber-600 hover:bg-amber-700 text-white px-4 py-2 rounded-lg text-sm font-medium">
              + Record Bonus
            </button>
          )}
          {tab === 'policy' && (
            <button onClick={() => { setPolicyForm({ factory_id: '', frequency: 'annual', notes: '' }); setPolicyError(''); setShowPolicyForm(true); }}
              className="bg-blue-600 hover:bg-blue-700 text-white px-4 py-2 rounded-lg text-sm font-medium">
              + Set Policy
            </button>
          )}
          {(tab === 'pending' || tab === 'confirmed') && (
            <button onClick={openAddPay}
              className="bg-green-600 hover:bg-green-700 text-white px-4 py-2 rounded-lg text-sm font-medium">
              + Add Payment
            </button>
          )}
        </div>
      </div>

      {/* Bonus summary strip */}
      {summary && (summary.total_confirmed_bonus > 0 || summary.total_pending_bonus > 0) && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <div className="bg-amber-50 rounded-xl p-4 border border-amber-200">
            <p className="text-xs text-amber-700 font-medium">Confirmed Bonuses</p>
            <p className="text-xl font-bold text-amber-900">{formatKES(summary.total_confirmed_bonus)}</p>
          </div>
          <div className="bg-yellow-50 rounded-xl p-4 border border-yellow-200">
            <p className="text-xs text-yellow-700 font-medium">Pending Bonuses</p>
            <p className="text-xl font-bold text-yellow-900">{formatKES(summary.total_pending_bonus)}</p>
          </div>
          {summary.by_factory?.map(f => (
            <div key={f.factory} className="bg-green-50 rounded-xl p-4 border border-green-200">
              <p className="text-xs text-green-700 font-medium">{f.factory} Bonus</p>
              <p className="text-xl font-bold text-green-900">{formatKES(f.total_bonus)}</p>
              <p className="text-xs text-gray-500">{f.total_kilos.toLocaleString()} kg</p>
            </div>
          ))}
        </div>
      )}

      {/* Tabs */}
      <div className="flex gap-2 flex-wrap">
        {TABS.map(t => (
          <button key={t.id} onClick={() => setTab(t.id)}
            className={`px-4 py-2 rounded-lg text-sm font-medium ${tab === t.id ? 'bg-green-700 text-white' : 'bg-white text-gray-600 border hover:bg-gray-50'}`}>
            {t.label}
          </button>
        ))}
      </div>

      {/* ── Pending payments ── */}
      {tab === 'pending' && (
        pending.length === 0
          ? <div className="bg-white rounded-lg shadow p-12 text-center text-gray-400">No pending payments.</div>
          : <div className="space-y-3">
              {pending.map(p => (
                <div key={p.id} className="bg-white rounded-lg shadow p-4">
                  <div className="flex items-start justify-between">
                    <div>
                      <p className="font-semibold text-gray-800">{factoryName(p.factory_id)}</p>
                      <p className="text-sm text-gray-500">{formatDate(p.month)}</p>
                    </div>
                    <div className="text-right">
                      <p className="font-bold text-green-800">{formatKES(p.net_pay)}</p>
                      <p className="text-xs text-gray-400">Gross: {formatKES(p.gross_pay)}</p>
                    </div>
                  </div>
                  {p.deductions?.length > 0 && (
                    <div className="mt-3 border-t pt-3 space-y-1">
                      <p className="text-xs font-medium text-gray-600 mb-1">Deductions</p>
                      {p.deductions.map((d, i) => (
                        <div key={i} className="flex justify-between text-xs text-gray-500">
                          <span>{d.name}</span><span>- {formatKES(d.amount)}</span>
                        </div>
                      ))}
                    </div>
                  )}
                  <div className="mt-3 flex gap-2">
                    <button onClick={() => handleApprove(p)}
                      className="flex-1 bg-green-600 hover:bg-green-700 text-white py-1.5 rounded-lg text-sm font-medium">
                      Approve & Confirm
                    </button>
                    <button onClick={() => openEditPay(p)} className="px-3 py-1.5 border rounded-lg text-sm">Edit</button>
                    <button onClick={() => handleDeletePayment(p)} className="px-3 py-1.5 text-red-500 border border-red-200 rounded-lg text-sm">Delete</button>
                  </div>
                </div>
              ))}
            </div>
      )}

      {/* ── Confirmed payments ── */}
      {tab === 'confirmed' && (
        confirmed.length === 0
          ? <div className="bg-white rounded-lg shadow p-12 text-center text-gray-400">No confirmed payments yet.</div>
          : <div className="bg-white rounded-lg shadow overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-green-50 text-green-900">
                  <tr>
                    <th className="text-left px-4 py-3">Month</th>
                    <th className="text-left px-4 py-3">Factory</th>
                    <th className="text-right px-4 py-3">Gross</th>
                    <th className="text-right px-4 py-3">Deductions</th>
                    <th className="text-right px-4 py-3">Net Pay</th>
                    <th className="px-4 py-3"></th>
                  </tr>
                </thead>
                <tbody>
                  {confirmed.map(p => {
                    const deductTotal = (p.deductions || []).reduce((s, d) => s + Number(d.amount), 0);
                    return (
                      <tr key={p.id} className="border-t hover:bg-gray-50">
                        <td className="px-4 py-3">{p.month?.slice(0, 7)}</td>
                        <td className="px-4 py-3">{factoryName(p.factory_id)}</td>
                        <td className="px-4 py-3 text-right">{formatKES(p.gross_pay)}</td>
                        <td className="px-4 py-3 text-right text-red-600">- {formatKES(deductTotal)}</td>
                        <td className="px-4 py-3 text-right font-bold text-green-800">{formatKES(p.net_pay)}</td>
                        <td className="px-4 py-3 text-right">
                          <button onClick={() => handleDeletePayment(p)} className="text-red-500 hover:underline text-xs">Delete</button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
      )}

      {/* ── Bonus payments ── */}
      {tab === 'bonus' && (
        <div className="space-y-4">
          {/* Explanation banner */}
          <div className="bg-amber-50 border border-amber-200 rounded-lg p-4 text-sm text-amber-800">
            <p className="font-semibold mb-1">What is a factory bonus?</p>
            <p>After your green leaf is processed and sold at auction, the factory determines the actual value achieved. If it exceeds the standard price paid during the season, they declare a <strong>bonus price per kg</strong> — applied to every kilo you delivered in that period.</p>
            <p className="mt-1 text-xs text-amber-600">Total bonus = total kg delivered in period × bonus price per kg. Bonuses count as income once confirmed.</p>
          </div>

          {/* Pending bonuses */}
          {pendingBonus.length > 0 && (
            <div>
              <h3 className="text-sm font-semibold text-gray-700 mb-2">Pending — Review & Confirm</h3>
              <div className="space-y-3">
                {pendingBonus.map(b => (
                  <div key={b.id} className="bg-white rounded-lg shadow p-4 border-l-4 border-amber-400">
                    <div className="flex items-start justify-between">
                      <div>
                        <p className="font-semibold text-gray-800">{b.factory_name}</p>
                        <p className="text-sm text-gray-500">Period: {b.period_start} → {b.period_end}</p>
                        <p className="text-xs text-gray-400 mt-0.5">{Number(b.total_kilos).toLocaleString()} kg × KES {Number(b.bonus_price_per_kg).toFixed(2)}/kg</p>
                        {b.notes && <p className="text-xs text-gray-400 italic mt-0.5">{b.notes}</p>}
                      </div>
                      <div className="text-right shrink-0">
                        <p className="font-bold text-amber-800 text-lg">{formatKES(b.total_bonus)}</p>
                        <span className="text-xs bg-amber-100 text-amber-700 px-2 py-0.5 rounded">Pending</span>
                      </div>
                    </div>
                    <div className="mt-3 flex gap-2">
                      <button onClick={() => handleConfirmBonus(b)}
                        className="flex-1 bg-amber-600 hover:bg-amber-700 text-white py-1.5 rounded-lg text-sm font-medium">
                        Confirm Bonus
                      </button>
                      <button onClick={() => handleDeleteBonus(b)} className="px-3 py-1.5 text-red-500 border border-red-200 rounded-lg text-sm">Delete</button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Confirmed bonuses */}
          {confirmedBonus.length > 0 && (
            <div>
              <h3 className="text-sm font-semibold text-gray-700 mb-2">Confirmed Bonuses</h3>
              <div className="bg-white rounded-lg shadow overflow-x-auto">
                <table className="w-full text-sm">
                  <thead className="bg-amber-50 text-amber-900">
                    <tr>
                      <th className="text-left px-4 py-3">Factory</th>
                      <th className="text-left px-4 py-3">Period</th>
                      <th className="text-right px-4 py-3">Total kg</th>
                      <th className="text-right px-4 py-3">Price/kg</th>
                      <th className="text-right px-4 py-3">Bonus</th>
                      <th className="px-4 py-3"></th>
                    </tr>
                  </thead>
                  <tbody>
                    {confirmedBonus.map(b => (
                      <tr key={b.id} className="border-t hover:bg-gray-50">
                        <td className="px-4 py-3 font-medium">{b.factory_name}</td>
                        <td className="px-4 py-3 text-gray-500 text-xs">{b.period_start} → {b.period_end}</td>
                        <td className="px-4 py-3 text-right">{Number(b.total_kilos).toLocaleString()} kg</td>
                        <td className="px-4 py-3 text-right">KES {Number(b.bonus_price_per_kg).toFixed(2)}</td>
                        <td className="px-4 py-3 text-right font-bold text-amber-800">{formatKES(b.total_bonus)}</td>
                        <td className="px-4 py-3 text-right">
                          <button onClick={() => handleDeleteBonus(b)} className="text-red-500 hover:underline text-xs">Delete</button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {bonuses.length === 0 && (
            <div className="bg-white rounded-lg shadow p-12 text-center text-gray-400">
              No bonus records yet. Click <strong>+ Record Bonus</strong> when your factory declares a bonus price.
            </div>
          )}
        </div>
      )}

      {/* ── Bonus Policy ── */}
      {tab === 'policy' && (
        <div className="space-y-4">
          <div className="bg-blue-50 border border-blue-200 rounded-lg p-4 text-sm text-blue-800">
            Set each factory's bonus frequency so the system can suggest the correct period when you record a bonus. This is updated annually — change it if the factory changes their policy.
          </div>

          {policies.length === 0 ? (
            <div className="bg-white rounded-lg shadow p-12 text-center text-gray-400">
              No bonus policies configured. Click <strong>+ Set Policy</strong> for each factory.
            </div>
          ) : (
            <div className="bg-white rounded-lg shadow overflow-hidden">
              <table className="w-full text-sm">
                <thead className="bg-blue-50 text-blue-900">
                  <tr>
                    <th className="text-left px-4 py-3">Factory</th>
                    <th className="text-left px-4 py-3">Frequency</th>
                    <th className="text-left px-4 py-3">Notes</th>
                    <th className="px-4 py-3"></th>
                  </tr>
                </thead>
                <tbody>
                  {policies.map(p => (
                    <tr key={p.id} className="border-t hover:bg-gray-50">
                      <td className="px-4 py-3 font-medium">{p.factory_name}</td>
                      <td className="px-4 py-3">
                        <span className="bg-blue-100 text-blue-800 px-2 py-0.5 rounded text-xs font-medium">
                          {FREQ_LABELS[p.frequency] || p.frequency}
                        </span>
                        <p className="text-xs text-gray-400 mt-0.5">{FREQ_DESC[p.frequency]}</p>
                      </td>
                      <td className="px-4 py-3 text-gray-500 text-xs">{p.notes || '—'}</td>
                      <td className="px-4 py-3 text-right">
                        <button onClick={() => handleDeletePolicy(p)} className="text-red-500 hover:underline text-xs">Remove</button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* ══ Modals ══ */}

      {/* Payment form modal */}
      {showPayForm && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-md p-6">
            <h2 className="text-lg font-bold text-green-900 mb-4">{editing ? 'Edit Payment' : 'Add Payment'}</h2>
            {payError && <div className="mb-3 text-red-600 text-sm">{payError}</div>}
            <form onSubmit={handlePaySubmit} className="space-y-3">
              <select required value={payForm.factory_id} onChange={e => setPayForm({ ...payForm, factory_id: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 text-sm">
                <option value="">Select factory</option>
                {factories.map(f => <option key={f.id} value={f.id}>{f.name}</option>)}
              </select>
              <input required type="month" value={payForm.month} onChange={e => setPayForm({ ...payForm, month: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 text-sm" />
              <input required type="number" step="0.01" placeholder="Gross pay (KES)" value={payForm.gross_pay}
                onChange={e => setPayForm({ ...payForm, gross_pay: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 text-sm" />
              <input required type="number" step="0.01" placeholder="Net pay (KES)" value={payForm.net_pay}
                onChange={e => setPayForm({ ...payForm, net_pay: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 text-sm" />
              <select value={payForm.status} onChange={e => setPayForm({ ...payForm, status: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 text-sm">
                <option value="pending">Pending</option>
                <option value="confirmed">Confirmed</option>
              </select>
              <div className="flex gap-2 pt-2">
                <button type="submit" className="flex-1 bg-green-600 hover:bg-green-700 text-white py-2 rounded-lg text-sm font-medium">
                  {editing ? 'Save' : 'Add'}
                </button>
                <button type="button" onClick={() => setShowPayForm(false)} className="flex-1 border py-2 rounded-lg text-sm">Cancel</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Bonus record modal */}
      {showBonusForm && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-lg p-6 max-h-[90vh] overflow-y-auto">
            <h2 className="text-lg font-bold text-amber-900 mb-1">Record Factory Bonus</h2>
            <p className="text-sm text-gray-500 mb-4">
              Enter the bonus price per kg for each period as declared by the factory. Each period has its own price — the system computes kilos from your delivery records.
            </p>
            {bonusError && <div className="mb-3 text-red-600 text-sm">{bonusError}</div>}
            <form onSubmit={handleBonusSubmit} className="space-y-4">

              {/* Factory + Year row */}
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs text-gray-500 mb-1">Factory</label>
                  <select required value={bonusFactoryId}
                    onChange={e => handleBonusFactoryChange(e.target.value)}
                    className="w-full border rounded-lg px-3 py-2 text-sm">
                    <option value="">Select factory</option>
                    {factories.map(f => <option key={f.id} value={f.id}>{f.name}</option>)}
                  </select>
                </div>
                <div>
                  <label className="block text-xs text-gray-500 mb-1">Year</label>
                  <input type="number" min="2000" max="2099" value={bonusYear}
                    onChange={e => handleBonusYearChange(parseInt(e.target.value))}
                    className="w-full border rounded-lg px-3 py-2 text-sm" />
                </div>
              </div>

              {/* Period price grid */}
              {bonusFactoryId && bonusPeriods.length === 0 && (
                <div className="bg-yellow-50 border border-yellow-200 rounded-lg p-3 text-sm text-yellow-800">
                  No bonus policy set for this factory. Go to the <strong>Bonus Policy</strong> tab to configure one first.
                </div>
              )}

              {bonusPeriods.length > 0 && (
                <div>
                  <div className="flex items-center justify-between mb-2">
                    <label className="text-xs font-medium text-gray-600">
                      Bonus price per period — tick each period the factory declared a bonus for
                    </label>
                    <button type="button"
                      onClick={() => setBonusPeriods(ps => ps.map(p => ({ ...p, include: !ps.every(x => x.include) })))}
                      className="text-xs text-amber-600 hover:underline">
                      {bonusPeriods.every(p => p.include) ? 'Deselect all' : 'Select all'}
                    </button>
                  </div>
                  <div className="space-y-2">
                    {bonusPeriods.map((p, idx) => (
                      <div key={p.start}
                        className={`border rounded-lg p-3 transition-colors ${p.include ? 'border-amber-400 bg-amber-50' : 'border-gray-200 bg-gray-50'}`}>
                        <label className="flex items-center gap-3 cursor-pointer">
                          <input type="checkbox" checked={p.include}
                            onChange={e => updatePeriodRow(idx, 'include', e.target.checked)}
                            className="rounded" />
                          <div className="flex-1 min-w-0">
                            <span className="font-medium text-sm text-gray-800">{p.label}</span>
                            <span className="text-xs text-gray-400 ml-2">{p.start} → {p.end}</span>
                          </div>
                        </label>
                        {p.include && (
                          <div className="mt-2 pl-7 grid grid-cols-2 gap-2">
                            <div>
                              <label className="text-xs text-gray-500 mb-0.5 block">Bonus price/kg (KES)</label>
                              <input required type="number" step="0.0001" min="0.0001"
                                placeholder="e.g. 4.50"
                                value={p.price}
                                onChange={e => updatePeriodRow(idx, 'price', e.target.value)}
                                className="w-full border rounded px-2 py-1.5 text-sm" />
                            </div>
                            <div>
                              <label className="text-xs text-gray-500 mb-0.5 block">Notes (optional)</label>
                              <input type="text" placeholder="e.g. Auction ref..."
                                value={p.notes}
                                onChange={e => updatePeriodRow(idx, 'notes', e.target.value)}
                                className="w-full border rounded px-2 py-1.5 text-sm" />
                            </div>
                            {p.price && (
                              <p className="col-span-2 text-xs text-amber-700">
                                Formula: total kg delivered to {factories.find(f => f.id === bonusFactoryId)?.name} between {p.start} and {p.end} × KES {parseFloat(p.price).toFixed(4)}/kg
                              </p>
                            )}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                  <p className="text-xs text-gray-400 mt-2">
                    Each selected period creates a separate bonus record (pending). Confirm each one after reviewing.
                  </p>
                </div>
              )}

              <div className="flex gap-2 pt-1">
                <button type="submit"
                  disabled={bonusPeriods.length === 0}
                  className="flex-1 bg-amber-600 hover:bg-amber-700 disabled:opacity-50 text-white py-2 rounded-lg text-sm font-medium">
                  Record {bonusPeriods.filter(p => p.include && p.price).length > 1
                    ? `${bonusPeriods.filter(p => p.include && p.price).length} Bonuses`
                    : 'Bonus'}
                </button>
                <button type="button" onClick={() => setShowBonusForm(false)} className="flex-1 border py-2 rounded-lg text-sm">Cancel</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Policy form modal */}
      {showPolicyForm && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-md p-6">
            <h2 className="text-lg font-bold text-blue-900 mb-1">Set Bonus Policy</h2>
            <p className="text-sm text-gray-500 mb-4">Configure how often a factory issues bonus payments.</p>
            {policyError && <div className="mb-3 text-red-600 text-sm">{policyError}</div>}
            <form onSubmit={handlePolicySubmit} className="space-y-3">
              <div>
                <label className="block text-xs text-gray-500 mb-1">Factory</label>
                <select required value={policyForm.factory_id}
                  onChange={e => setPolicyForm(f => ({ ...f, factory_id: e.target.value }))}
                  className="w-full border rounded-lg px-3 py-2 text-sm">
                  <option value="">Select factory</option>
                  {factories.map(f => <option key={f.id} value={f.id}>{f.name}</option>)}
                </select>
              </div>
              <div>
                <label className="block text-xs text-gray-500 mb-1">Bonus frequency</label>
                {Object.entries(FREQ_LABELS).map(([val, label]) => (
                  <label key={val} className={`flex items-start gap-3 p-3 rounded-lg border mb-2 cursor-pointer ${policyForm.frequency === val ? 'border-blue-500 bg-blue-50' : 'border-gray-200 hover:bg-gray-50'}`}>
                    <input type="radio" name="freq" value={val} checked={policyForm.frequency === val}
                      onChange={() => setPolicyForm(f => ({ ...f, frequency: val }))}
                      className="mt-0.5" />
                    <div>
                      <p className="font-medium text-sm">{label}</p>
                      <p className="text-xs text-gray-500">{FREQ_DESC[val]}</p>
                    </div>
                  </label>
                ))}
              </div>
              <div>
                <label className="block text-xs text-gray-500 mb-1">Notes (optional)</label>
                <textarea placeholder="e.g. Kapchorua pays annual bonus in Jan each year" rows={2}
                  value={policyForm.notes}
                  onChange={e => setPolicyForm(f => ({ ...f, notes: e.target.value }))}
                  className="w-full border rounded-lg px-3 py-2 text-sm" />
              </div>
              <div className="flex gap-2 pt-2">
                <button type="submit" className="flex-1 bg-blue-600 hover:bg-blue-700 text-white py-2 rounded-lg text-sm font-medium">
                  Save Policy
                </button>
                <button type="button" onClick={() => setShowPolicyForm(false)} className="flex-1 border py-2 rounded-lg text-sm">Cancel</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
