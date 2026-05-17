import React, { useEffect, useState } from 'react';
import { ComposedChart, Bar, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts';
import { api, formatKg } from '../api';

export default function Weather() {
  const [overlay, setOverlay] = useState([]);
  const [correlation, setCorrelation] = useState(null);
  const [current, setCurrent] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      api.get('/api/v1/weather/current').then((r) => setCurrent(r?.data || null)),
      api.get('/api/v1/weather/overlay?months=12').then((r) => setOverlay(r?.data || [])),
      api.get('/api/v1/weather/correlation?months=12').then((r) => setCorrelation(r?.data || null)),
    ]).finally(() => setLoading(false));
  }, []);

  if (loading) return <div className="text-green-700 p-8">Loading weather data...</div>;

  const r = correlation?.correlation_coefficient;
  const p = correlation?.p_value;
  const strength = Math.abs(r) > 0.7 ? 'Strong' : Math.abs(r) > 0.4 ? 'Moderate' : 'Weak';
  const direction = r >= 0 ? 'positive' : 'negative';

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-green-900">Weather & Production</h1>
        <p className="text-gray-500 text-sm">Rainfall vs yield correlation analysis</p>
      </div>

      {current && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <div className="bg-white rounded-lg shadow p-4">
            <p className="text-xs text-gray-500">Today's Rainfall</p>
            <p className="text-2xl font-bold text-blue-700">{Number(current.rainfall_mm || 0).toFixed(1)} mm</p>
          </div>
          <div className="bg-white rounded-lg shadow p-4">
            <p className="text-xs text-gray-500">Min Temp</p>
            <p className="text-2xl font-bold text-green-700">{Number(current.temp_min || 0).toFixed(1)}°C</p>
          </div>
          <div className="bg-white rounded-lg shadow p-4">
            <p className="text-xs text-gray-500">Max Temp</p>
            <p className="text-2xl font-bold text-orange-600">{Number(current.temp_max || 0).toFixed(1)}°C</p>
          </div>
          <div className="bg-white rounded-lg shadow p-4">
            <p className="text-xs text-gray-500">Region</p>
            <p className="text-lg font-bold text-gray-700 capitalize">{current.region || '-'}</p>
          </div>
        </div>
      )}

      {r != null && (
        <div className="bg-white rounded-lg shadow p-4">
          <h2 className="font-semibold text-gray-700 mb-2">Rainfall–Yield Correlation</h2>
          <div className="flex items-center gap-4">
            <div className="text-4xl font-bold text-green-800">{Number(r).toFixed(3)}</div>
            <div>
              <p className="font-medium text-gray-700">{strength} {direction} correlation</p>
              <p className="text-sm text-gray-500">p-value: {p != null ? Number(p).toFixed(4) : 'N/A'}</p>
              <p className="text-sm text-gray-600 mt-1">
                {Math.abs(r) > 0.5
                  ? `More rainfall tends to associate with ${r > 0 ? 'higher' : 'lower'} green leaf yields.`
                  : 'Rainfall has limited linear impact on yield over this period.'}
              </p>
            </div>
          </div>
        </div>
      )}

      {overlay.length > 0 && (
        <div className="bg-white rounded-lg shadow p-4">
          <h2 className="font-semibold text-gray-700 mb-4">Monthly Rainfall vs Production (12 months)</h2>
          <ResponsiveContainer width="100%" height={280}>
            <ComposedChart data={overlay}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="month" tick={{ fontSize: 11 }} />
              <YAxis yAxisId="rain" orientation="left" tick={{ fontSize: 11 }} label={{ value: 'mm', angle: -90, position: 'insideLeft', style: { fontSize: 11 } }} />
              <YAxis yAxisId="kg" orientation="right" tick={{ fontSize: 11 }} label={{ value: 'kg', angle: 90, position: 'insideRight', style: { fontSize: 11 } }} />
              <Tooltip formatter={(v, name) => [name.includes('Rainfall') ? `${v} mm` : `${Number(v).toFixed(0)} kg`, name]} />
              <Legend />
              <Bar yAxisId="rain" dataKey="rainfall_mm" fill="#42A5F5" name="Rainfall (mm)" opacity={0.7} />
              <Line yAxisId="kg" type="monotone" dataKey="total_kg" stroke="#2E7D32" strokeWidth={2} dot={{ r: 3 }} name="Production (kg)" />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      )}

      {overlay.length === 0 && (
        <div className="bg-white rounded-lg shadow p-12 text-center text-gray-400">
          No data available. Add delivery records to see weather correlation.
        </div>
      )}
    </div>
  );
}
