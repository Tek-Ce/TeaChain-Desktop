import React, { useEffect, useState } from 'react';
import { api } from '../api';

function kes(n) {
  return `KES ${Number(n).toFixed(2)}`;
}

export default function Settings() {
  const [current, setCurrent] = useState(null);
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [newRate, setNewRate] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const [success, setSuccess] = useState(null);

  // ngrok / SMS state
  const [ngrok, setNgrok] = useState(null);
  const [ngrokToken, setNgrokToken] = useState('');
  const [ngrokDomain, setNgrokDomain] = useState('');
  const [ngrokSaving, setNgrokSaving] = useState(false);
  const [ngrokMsg, setNgrokMsg] = useState(null);
  const [copied, setCopied] = useState(false);

  async function load() {
    setLoading(true);
    try {
      const [cur, hist, ng] = await Promise.all([
        api.get('/api/v1/settings/labour-rate/current').then(r => r.data),
        api.get('/api/v1/settings/labour-rate/history').then(r => r.data),
        api.get('/api/v1/settings/ngrok').then(r => r.data).catch(() => null),
      ]);
      setCurrent(cur);
      setHistory(hist);
      setNgrok(ng);
      if (ng?.domain) setNgrokDomain(ng.domain);
    } catch (e) {
      setError('Failed to load settings.');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { load(); }, []);

  async function handleSaveNgrok(e) {
    e.preventDefault();
    if (!ngrokToken.trim()) { setNgrokMsg({ type: 'error', text: 'Authtoken is required.' }); return; }
    setNgrokSaving(true); setNgrokMsg(null);
    try {
      const res = await api.post('/api/v1/settings/ngrok', {
        authtoken: ngrokToken.trim(),
        domain: ngrokDomain.trim(),
      });
      if (res?.status === 'success') {
        setNgrokMsg({ type: 'success', text: res.message });
        setNgrokToken('');
        await load();
      } else {
        setNgrokMsg({ type: 'error', text: 'Failed to save.' });
      }
    } catch {
      setNgrokMsg({ type: 'error', text: 'Failed to save ngrok config.' });
    } finally {
      setNgrokSaving(false);
    }
  }

  async function handleClearNgrok() {
    if (!confirm('Remove ngrok config? SMS auto-import will stop on next restart.')) return;
    try {
      await api.delete('/api/v1/settings/ngrok');
      setNgrokMsg({ type: 'success', text: 'ngrok config cleared.' });
      await load();
    } catch {
      setNgrokMsg({ type: 'error', text: 'Failed to clear config.' });
    }
  }

  function copyWebhook() {
    const url = ngrok?.webhook_url;
    if (!url) return;
    navigator.clipboard.writeText(url).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    });
  }

  async function handleSetRate(e) {
    e.preventDefault();
    const rate = parseFloat(newRate);
    if (!rate || rate <= 0) { setError('Enter a valid rate greater than 0.'); return; }
    setSaving(true); setError(null); setSuccess(null);
    try {
      const res = await api.post('/api/v1/settings/labour-rate', { rate_kes_per_kg: rate });
      if (res?.status === 'success') {
        setSuccess(res.message);
        setNewRate('');
        await load();
      } else {
        setError(res?.detail || 'Failed to save rate.');
      }
    } catch (e) {
      setError('Failed to save rate.');
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="p-6 max-w-2xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-green-900">Settings</h1>
        <p className="text-sm text-gray-500 mt-1">Farm configuration and annual rates</p>
      </div>

      {/* Labour Rate Card */}
      <div className="bg-white rounded-xl shadow p-6 border border-gray-100">
        <h2 className="text-lg font-semibold text-gray-800 mb-1">Labour Rate (KES / KG)</h2>
        <p className="text-sm text-gray-500 mb-4">
          The amount paid to tea pluckers per kilogram of green leaf harvested.
          This rate can be set <span className="font-medium text-green-700">once per calendar year</span>.
        </p>

        {loading ? (
          <div className="text-gray-400 text-sm">Loading…</div>
        ) : (
          <>
            {/* Current rate banner */}
            <div className="flex items-center gap-4 mb-6">
              <div className="bg-green-50 border border-green-200 rounded-lg px-6 py-4 flex-1">
                <div className="text-xs text-green-600 uppercase tracking-wide font-medium">Current Rate</div>
                <div className="text-3xl font-bold text-green-800 mt-1">
                  {kes(current?.rate_kes_per_kg ?? 9)}<span className="text-base font-normal text-green-600"> / KG</span>
                </div>
                <div className="text-xs text-gray-500 mt-1">
                  {current?.is_current_year
                    ? `Set on ${current.set_on} for ${current.current_year}`
                    : current?.effective_year
                      ? `Carried over from ${current.effective_year} — not yet set for ${current?.current_year}`
                      : 'Default rate — not yet set for this year'}
                </div>
              </div>

              <div className="text-center">
                {current?.can_set_this_year ? (
                  <span className="inline-block bg-amber-100 text-amber-700 text-xs font-medium px-3 py-1 rounded-full">
                    Not set for {current.current_year}
                  </span>
                ) : (
                  <span className="inline-block bg-green-100 text-green-700 text-xs font-medium px-3 py-1 rounded-full">
                    Set for {current?.current_year}
                  </span>
                )}
              </div>
            </div>

            {/* Set rate form — only if not yet set this year */}
            {current?.can_set_this_year ? (
              <form onSubmit={handleSetRate} className="space-y-3">
                <label className="block text-sm font-medium text-gray-700">
                  Set rate for {current?.current_year}
                </label>
                <div className="flex gap-3">
                  <div className="relative flex-1">
                    <span className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400 text-sm">KES</span>
                    <input
                      type="number"
                      step="0.50"
                      min="1"
                      max="1000"
                      value={newRate}
                      onChange={e => setNewRate(e.target.value)}
                      placeholder="e.g. 9.00"
                      className="w-full pl-12 pr-16 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-green-500"
                      required
                    />
                    <span className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 text-sm">/ KG</span>
                  </div>
                  <button
                    type="submit"
                    disabled={saving}
                    className="px-5 py-2 bg-green-700 hover:bg-green-800 text-white text-sm font-medium rounded-lg disabled:opacity-50"
                  >
                    {saving ? 'Saving…' : 'Set Rate'}
                  </button>
                </div>
                <p className="text-xs text-gray-400">
                  Once saved, this rate cannot be changed until next year.
                  Labour expenses in Excel imports will use this rate.
                </p>
              </form>
            ) : (
              <div className="text-sm text-gray-500 bg-gray-50 rounded-lg px-4 py-3">
                The labour rate for <strong>{current?.current_year}</strong> has been locked.
                You can update it again from <strong>1 January {(current?.current_year ?? 0) + 1}</strong>.
              </div>
            )}

            {error && (
              <div className="mt-3 text-sm text-red-600 bg-red-50 border border-red-200 rounded-lg px-4 py-2">
                {error}
              </div>
            )}
            {success && (
              <div className="mt-3 text-sm text-green-700 bg-green-50 border border-green-200 rounded-lg px-4 py-2">
                {success}
              </div>
            )}
          </>
        )}
      </div>

      {/* SMS Integration Card */}
      <div className="bg-white rounded-xl shadow p-6 border border-gray-100">
        <h2 className="text-lg font-semibold text-gray-800 mb-1">SMS Integration</h2>
        <p className="text-sm text-gray-500 mb-4">
          Connect Africa's Talking to automatically import tea deliveries and payments
          from SMS messages sent by your factory.
          Uses <span className="font-medium text-green-700">ngrok</span> to create a
          secure public tunnel to this desktop app.
        </p>

        {/* Tunnel status badge */}
        <div className="flex items-center gap-3 mb-5">
          {ngrok?.tunnel_active ? (
            <span className="inline-flex items-center gap-1.5 bg-green-100 text-green-700 text-xs font-medium px-3 py-1 rounded-full">
              <span className="w-2 h-2 bg-green-500 rounded-full inline-block"></span>
              Tunnel active
            </span>
          ) : (
            <span className="inline-flex items-center gap-1.5 bg-gray-100 text-gray-500 text-xs font-medium px-3 py-1 rounded-full">
              <span className="w-2 h-2 bg-gray-400 rounded-full inline-block"></span>
              {ngrok?.configured ? 'Tunnel not running — restart TeaChain' : 'Not configured'}
            </span>
          )}
        </div>

        {/* Webhook URL display */}
        {ngrok?.webhook_url && (
          <div className="mb-5">
            <label className="block text-xs font-medium text-gray-500 uppercase tracking-wide mb-1">
              Africa's Talking Webhook URL
            </label>
            <div className="flex items-center gap-2">
              <code className="flex-1 bg-gray-50 border border-gray-200 rounded-lg px-3 py-2 text-xs text-green-800 font-mono break-all">
                {ngrok.webhook_url}
              </code>
              <button
                onClick={copyWebhook}
                className="px-3 py-2 bg-green-700 hover:bg-green-800 text-white text-xs rounded-lg whitespace-nowrap"
              >
                {copied ? 'Copied!' : 'Copy'}
              </button>
            </div>
            <p className="text-xs text-gray-400 mt-1">
              Paste this URL in your Africa's Talking dashboard under SMS → Callback URL.
            </p>
          </div>
        )}

        {/* Config form */}
        <form onSubmit={handleSaveNgrok} className="space-y-3">
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">
              ngrok Authtoken
              {ngrok?.configured && (
                <span className="ml-2 text-xs font-normal text-gray-400">
                  (currently set: {ngrok.authtoken_hint})
                </span>
              )}
            </label>
            <input
              type="password"
              value={ngrokToken}
              onChange={e => setNgrokToken(e.target.value)}
              placeholder={ngrok?.configured ? 'Enter new token to replace' : 'Paste your ngrok authtoken'}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-green-500"
            />
            <p className="text-xs text-gray-400 mt-0.5">
              Get your token at <span className="text-green-600">dashboard.ngrok.com → Your Authtoken</span>
            </p>
          </div>

          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">
              Static Domain <span className="font-normal text-gray-400">(optional but recommended)</span>
            </label>
            <input
              type="text"
              value={ngrokDomain}
              onChange={e => setNgrokDomain(e.target.value)}
              placeholder="your-app.ngrok-free.app"
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-green-500"
            />
            <p className="text-xs text-gray-400 mt-0.5">
              Claim a free static domain at <span className="text-green-600">dashboard.ngrok.com → Domains</span>.
              Without it the URL changes every restart.
            </p>
          </div>

          <div className="flex gap-3 pt-1">
            <button
              type="submit"
              disabled={ngrokSaving}
              className="px-5 py-2 bg-green-700 hover:bg-green-800 text-white text-sm font-medium rounded-lg disabled:opacity-50"
            >
              {ngrokSaving ? 'Saving…' : 'Save & Restart to Apply'}
            </button>
            {ngrok?.configured && (
              <button
                type="button"
                onClick={handleClearNgrok}
                className="px-4 py-2 bg-gray-100 hover:bg-gray-200 text-gray-600 text-sm rounded-lg"
              >
                Remove
              </button>
            )}
          </div>
        </form>

        {ngrokMsg && (
          <div className={`mt-3 text-sm rounded-lg px-4 py-2 ${
            ngrokMsg.type === 'error'
              ? 'text-red-600 bg-red-50 border border-red-200'
              : 'text-green-700 bg-green-50 border border-green-200'
          }`}>
            {ngrokMsg.text}
          </div>
        )}

        {/* Setup guide */}
        <details className="mt-5">
          <summary className="text-xs font-medium text-gray-500 cursor-pointer hover:text-gray-700">
            Setup guide — first time?
          </summary>
          <ol className="mt-3 space-y-1.5 text-xs text-gray-600 list-decimal list-inside">
            <li>Download <span className="font-medium">ngrok.exe</span> from ngrok.com/download and place it in the same folder as TeaChain.exe</li>
            <li>Create a free account at <span className="font-medium">ngrok.com</span></li>
            <li>Go to <span className="font-medium">dashboard.ngrok.com → Your Authtoken</span> and copy it</li>
            <li>Go to <span className="font-medium">dashboard.ngrok.com → Domains</span>, claim your free static domain</li>
            <li>Paste both above and click Save</li>
            <li>Restart TeaChain — the tunnel starts automatically</li>
            <li>Copy the Webhook URL above and paste it in <span className="font-medium">Africa's Talking → SMS → Callback URL</span></li>
            <li>In TeaChain, set each factory's <span className="font-medium">SMS Sender Number</span> to match the number AT uses</li>
          </ol>
        </details>
      </div>

      {/* History table */}
      {history.length > 0 && (
        <div className="bg-white rounded-xl shadow p-6 border border-gray-100">
          <h2 className="text-base font-semibold text-gray-700 mb-3">Rate History</h2>
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs text-gray-500 border-b">
                <th className="pb-2">Year</th>
                <th className="pb-2">Rate (KES / KG)</th>
                <th className="pb-2">Set On</th>
              </tr>
            </thead>
            <tbody>
              {history.map(row => (
                <tr key={row.year} className={`border-b last:border-0 ${row.is_current_year ? 'bg-green-50' : ''}`}>
                  <td className="py-2 font-medium text-gray-800">
                    {row.year}
                    {row.is_current_year && (
                      <span className="ml-2 text-xs bg-green-100 text-green-700 px-2 py-0.5 rounded-full">current</span>
                    )}
                  </td>
                  <td className="py-2 text-gray-700">{kes(row.rate_kes_per_kg)}</td>
                  <td className="py-2 text-gray-500">{row.set_on}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
