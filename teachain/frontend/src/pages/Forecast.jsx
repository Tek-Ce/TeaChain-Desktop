import React, { useEffect, useState } from 'react';
import { AreaChart, Area, BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts';
import { api, formatKES, formatKg } from '../api';

export default function Forecast() {
  const [fields, setFields] = useState([]);
  const [fieldId, setFieldId] = useState('');
  const [quarter, setQuarter] = useState(() => {
    const d = new Date();
    const qStart = new Date(d.getFullYear(), Math.floor(d.getMonth() / 3) * 3, 1);
    return qStart.toISOString().slice(0, 10);
  });
  const [harvest, setHarvest] = useState(null);
  const [backtest, setBacktest] = useState(null);
  const [income, setIncome] = useState(null);
  const [loading, setLoading] = useState(false);
  const [loadingIncome, setLoadingIncome] = useState(false);

  useEffect(() => {
    api.get('/api/v1/fields/').then((r) => setFields(r?.data || []));
  }, []);

  const loadForecast = async () => {
    if (!fieldId) return;
    setLoading(true);
    setBacktest(null);
    const [forecastRes, backtestRes] = await Promise.all([
      api.get(`/api/v1/forecast/harvest?field_id=${fieldId}&quarter=${quarter}`),
      api.get(`/api/v1/forecast/backtest?field_id=${fieldId}`).catch(() => null),
    ]);
    setHarvest(forecastRes?.data || forecastRes || null);
    setBacktest(backtestRes?.data || null);
    setLoading(false);
  };

  const loadIncome = async () => {
    setLoadingIncome(true);
    const res = await api.get(`/api/v1/forecast/income?quarter=${quarter}`);
    setIncome(res?.data || res || null);
    setLoadingIncome(false);
  };

  const chartData = harvest?.months?.map((m) => ({
    month: m.month,
    predicted: Number(m.predicted_kg || 0),
    lower: Number(m.lower || 0),
    upper: Number(m.upper || 0),
  })) || [];

  const quarterOptions = [];
  for (let y = new Date().getFullYear() - 1; y <= new Date().getFullYear() + 1; y++) {
    for (let q = 0; q < 4; q++) {
      const d = new Date(y, q * 3, 1);
      quarterOptions.push({ label: `Q${q + 1} ${y}`, value: d.toISOString().slice(0, 10) });
    }
  }

  const isIntegrated = harvest?.model === 'integrated_v1';
  const modelLabel = isIntegrated ? 'Enhanced (Integrated Model)' : harvest?.model || 'STL';

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-green-900">Forecast</h1>
        <p className="text-gray-500 text-sm">Seasonal harvest and income predictions</p>
      </div>

      <div className="bg-amber-50 border border-amber-200 rounded-lg p-3 text-sm text-amber-800">
        Forecasts require at least 12 months of delivery records per field.
      </div>

      {/* Harvest Forecast */}
      <div className="bg-white rounded-lg shadow p-4 space-y-4">
        <h2 className="font-semibold text-gray-700">Harvest Forecast</h2>
        <div className="flex flex-wrap gap-3 items-end">
          <div>
            <label className="block text-xs text-gray-500 mb-1">Field</label>
            <select value={fieldId} onChange={(e) => setFieldId(e.target.value)}
              className="border rounded-lg px-3 py-2 text-sm">
              <option value="">Select field</option>
              {fields.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
            </select>
          </div>
          <div>
            <label className="block text-xs text-gray-500 mb-1">Quarter</label>
            <select value={quarter} onChange={(e) => setQuarter(e.target.value)}
              className="border rounded-lg px-3 py-2 text-sm">
              {quarterOptions.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          </div>
          <button onClick={loadForecast} disabled={!fieldId || loading}
            className="bg-green-600 hover:bg-green-700 text-white px-4 py-2 rounded-lg text-sm font-medium disabled:opacity-50">
            {loading ? 'Forecasting...' : 'Run Forecast'}
          </button>
        </div>

        {harvest && (
          harvest.error ? (
            <div className="bg-amber-50 border border-amber-200 rounded-lg p-4">
              <p className="text-amber-800 font-medium">{harvest.error}</p>
              {harvest.months_available != null && (
                <p className="text-amber-600 text-sm mt-1">{harvest.months_available} months of data available. Need 12.</p>
              )}
            </div>
          ) : (
            <>
              {/* Model badge + quality indicators */}
              <div className="flex flex-wrap items-center gap-3">
                <span className={`px-3 py-1 rounded-full text-xs font-medium ${isIntegrated ? 'bg-blue-100 text-blue-800' : 'bg-gray-100 text-gray-700'}`}>
                  {isIntegrated ? '⚡ ' : ''}{modelLabel}
                </span>
                {harvest.r_squared != null && (
                  <span className={`text-xs px-2 py-1 rounded ${harvest.r_squared >= 0.5 ? 'bg-green-100 text-green-800' : 'bg-yellow-100 text-yellow-800'}`}>
                    R² = {Number(harvest.r_squared).toFixed(3)}
                  </span>
                )}
                {backtest?.mape != null && (
                  <span className="text-xs px-2 py-1 rounded bg-gray-100 text-gray-700">
                    MAPE = {Number(backtest.mape).toFixed(1)}%
                  </span>
                )}
                {backtest?.rmse != null && (
                  <span className="text-xs px-2 py-1 rounded bg-gray-100 text-gray-700">
                    RMSE = {Number(backtest.rmse).toFixed(1)} kg
                  </span>
                )}
              </div>

              <div className="grid grid-cols-3 gap-3">
                {harvest.months?.map((m) => (
                  <div key={m.month} className="bg-green-50 rounded-lg p-3">
                    <p className="text-xs text-gray-500">{m.month}</p>
                    <p className="text-lg font-bold text-green-800">{formatKg(m.predicted_kg)}</p>
                    <p className="text-xs text-gray-400">{formatKg(m.lower)} – {formatKg(m.upper)}</p>
                  </div>
                ))}
              </div>

              {chartData.length > 0 && (
                <ResponsiveContainer width="100%" height={220}>
                  <AreaChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip formatter={(v) => [`${Number(v).toFixed(1)} kg`, '']} />
                    <Area type="monotone" dataKey="upper" stroke="transparent" fill="#C8E6C9" name="Upper bound" />
                    <Area type="monotone" dataKey="predicted" stroke="#2E7D32" fill="#A5D6A7" name="Predicted kg" />
                    <Area type="monotone" dataKey="lower" stroke="transparent" fill="#FFFFFF" name="Lower bound" />
                  </AreaChart>
                </ResponsiveContainer>
              )}

              <p className="text-xs text-gray-400">
                Model: {modelLabel} · {harvest.data_months} months of data · 80% confidence interval
                {isIntegrated && ' · Accounts for fertilizer, rainfall, and pruning phase'}
              </p>

              {/* Backtest details */}
              {backtest && !backtest.error && (
                <div className="bg-gray-50 rounded-lg p-3 text-xs text-gray-600">
                  <p className="font-medium mb-1">Model Backtest (held-out last 3 months)</p>
                  <div className="flex gap-4">
                    {backtest.mape != null && <span>MAPE: <strong>{Number(backtest.mape).toFixed(1)}%</strong></span>}
                    {backtest.rmse != null && <span>RMSE: <strong>{Number(backtest.rmse).toFixed(1)} kg</strong></span>}
                    {backtest.r_squared != null && <span>R²: <strong>{Number(backtest.r_squared).toFixed(3)}</strong></span>}
                  </div>
                </div>
              )}
            </>
          )
        )}
      </div>

      {/* Income Forecast */}
      <div className="bg-white rounded-lg shadow p-4 space-y-4">
        <h2 className="font-semibold text-gray-700">Income Forecast</h2>
        <p className="text-sm text-gray-500">Projected income based on harvest forecast × recent price per kg × average deduction ratio.</p>
        <div className="flex gap-3 items-end">
          <div>
            <label className="block text-xs text-gray-500 mb-1">Quarter</label>
            <select value={quarter} onChange={(e) => setQuarter(e.target.value)}
              className="border rounded-lg px-3 py-2 text-sm">
              {quarterOptions.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          </div>
          <button onClick={loadIncome} disabled={loadingIncome}
            className="bg-green-600 hover:bg-green-700 text-white px-4 py-2 rounded-lg text-sm font-medium disabled:opacity-50">
            {loadingIncome ? 'Loading...' : 'Project Income'}
          </button>
        </div>

        {income && (
          income.error ? (
            <div className="bg-amber-50 border border-amber-200 rounded-lg p-4 text-amber-800">
              {income.error}
            </div>
          ) : income.months?.length === 0 ? (
            <div className="bg-amber-50 border border-amber-200 rounded-lg p-4">
              <p className="text-amber-800 font-medium">Income projection not yet available</p>
              <p className="text-amber-600 text-sm mt-1">
                Requires harvest forecasts across all your fields. Ensure at least 12 months of delivery data per field.
              </p>
            </div>
          ) : (
            <>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                {income.months?.map((m) => (
                  <div key={m.month} className="bg-green-50 rounded-lg p-4">
                    <p className="text-sm text-gray-500">{m.month}</p>
                    <p className="text-xl font-bold text-green-800">{formatKES(m.predicted_net_kes)}</p>
                    <p className="text-xs text-gray-500">Gross: {formatKES(m.predicted_gross_kes)}</p>
                    <p className="text-xs text-gray-400">Range: {formatKES(m.lower_net_kes)} – {formatKES(m.upper_net_kes)}</p>
                    <p className="text-xs text-gray-400 mt-1">{formatKg(m.predicted_kg)} est.</p>
                  </div>
                ))}
              </div>

              {income.months?.length > 0 && (
                <ResponsiveContainer width="100%" height={200}>
                  <BarChart data={income.months}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => `${(v / 1000).toFixed(0)}K`} />
                    <Tooltip formatter={(v) => [formatKES(v)]} />
                    <Legend />
                    <Bar dataKey="predicted_net_kes" fill="#2E7D32" name="Net Income (KES)" />
                  </BarChart>
                </ResponsiveContainer>
              )}

              {income.avg_price_per_kg != null && (
                <div className="text-xs text-gray-400">
                  Based on avg price {formatKES(income.avg_price_per_kg)}/kg · avg deduction {(Number(income.avg_deduction_ratio || 0) * 100).toFixed(1)}% · Model: {income.model}
                </div>
              )}
            </>
          )
        )}
      </div>
    </div>
  );
}
