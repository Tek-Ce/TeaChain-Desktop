import React, { useState, useRef } from 'react';
import { api, getToken } from '../api';

const MONTH_NAMES = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];

export default function ImportExcel() {
  const [file, setFile] = useState(null);
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const fileRef = useRef();

  const downloadTemplate = async () => {
    try {
      const token = getToken();
      const res = await fetch(`${import.meta.env.VITE_API_URL || 'http://localhost:8001'}/api/v1/import/template`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error('Failed to download template');
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'teachain_import_template.xlsx';
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError('Could not download template. Make sure you are logged in.');
    }
  };

  const handleFile = (e) => {
    const f = e.target.files[0];
    if (f) { setFile(f); setResult(null); setError(''); }
  };

  const handleUpload = async () => {
    if (!file) return;
    setLoading(true);
    setError('');
    setResult(null);
    try {
      const token = getToken();
      const form = new FormData();
      form.append('file', file);
      const res = await fetch(
        `${import.meta.env.VITE_API_URL || 'http://localhost:8001'}/api/v1/import/excel`,
        { method: 'POST', headers: { Authorization: `Bearer ${token}` }, body: form }
      );
      const json = await res.json();
      if (json.status === 'success') {
        setResult(json.data);
        setFile(null);
        if (fileRef.current) fileRef.current.value = '';
      } else {
        setError(json.detail || json.message || 'Import failed');
      }
    } catch (e) {
      setError('Network error. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6 max-w-2xl">
      <div>
        <h1 className="text-2xl font-bold text-green-900">Import Historical Data</h1>
        <p className="text-gray-500 text-sm mt-1">
          Load past delivery and payment records from an Excel file using the TeaChain template.
        </p>
      </div>

      {/* Step 1 — Download template */}
      <div className="bg-white rounded-xl shadow p-6 space-y-3">
        <div className="flex items-center gap-3">
          <span className="w-7 h-7 rounded-full bg-green-700 text-white text-sm font-bold flex items-center justify-center flex-shrink-0">1</span>
          <h2 className="font-semibold text-gray-800">Download the template</h2>
        </div>
        <p className="text-sm text-gray-500 pl-10">
          The template is pre-filled with your registered factories and fields.
          Two sheets: <strong>Deliveries</strong> (monthly KG per field per factory) and{' '}
          <strong>Payments</strong> (unit price per factory per month).
        </p>
        <div className="pl-10">
          <button
            onClick={downloadTemplate}
            className="bg-green-600 hover:bg-green-700 text-white px-4 py-2 rounded-lg text-sm font-medium"
          >
            Download Template (.xlsx)
          </button>
        </div>
      </div>

      {/* Step 2 — Fill in */}
      <div className="bg-white rounded-xl shadow p-6 space-y-3">
        <div className="flex items-center gap-3">
          <span className="w-7 h-7 rounded-full bg-green-700 text-white text-sm font-bold flex items-center justify-center flex-shrink-0">2</span>
          <h2 className="font-semibold text-gray-800">Fill in the data</h2>
        </div>
        <div className="pl-10 space-y-1 text-sm text-gray-600">
          <p><strong>Deliveries sheet:</strong> Enter total KG delivered per month for each factory + field row. Leave 0 if no delivery that month.</p>
          <p><strong>Payments sheet:</strong> Enter the unit price (KES/KG) each factory paid per month.</p>
          <p className="text-green-700 font-medium">Labour expense (11 KES/KG) is calculated automatically — no column needed.</p>
          <p className="text-amber-600">One file = one year. Change the Year cell (B1) on the Deliveries sheet before filling.</p>
        </div>
      </div>

      {/* Step 3 — Upload */}
      <div className="bg-white rounded-xl shadow p-6 space-y-4">
        <div className="flex items-center gap-3">
          <span className="w-7 h-7 rounded-full bg-green-700 text-white text-sm font-bold flex items-center justify-center flex-shrink-0">3</span>
          <h2 className="font-semibold text-gray-800">Upload the completed file</h2>
        </div>

        <div className="pl-10 space-y-3">
          <label className="block">
            <div className={`border-2 border-dashed rounded-lg px-6 py-8 text-center cursor-pointer transition-colors ${
              file ? 'border-green-500 bg-green-50' : 'border-gray-300 hover:border-green-400'
            }`}>
              <input
                ref={fileRef}
                type="file"
                accept=".xlsx,.xlsm"
                onChange={handleFile}
                className="hidden"
              />
              {file ? (
                <div>
                  <p className="font-medium text-green-800">{file.name}</p>
                  <p className="text-xs text-gray-500 mt-1">{(file.size / 1024).toFixed(1)} KB — click to change</p>
                </div>
              ) : (
                <div>
                  <p className="text-gray-500 text-sm">Click to select your completed Excel file</p>
                  <p className="text-xs text-gray-400 mt-1">.xlsx files only</p>
                </div>
              )}
            </div>
          </label>

          {error && (
            <div className="p-3 bg-red-50 border border-red-200 text-red-700 rounded-lg text-sm">
              {error}
            </div>
          )}

          <button
            onClick={handleUpload}
            disabled={!file || loading}
            className="w-full bg-green-600 hover:bg-green-700 disabled:opacity-40 text-white font-semibold py-2.5 rounded-lg transition-colors"
          >
            {loading ? 'Importing…' : 'Import Data'}
          </button>
        </div>
      </div>

      {/* Result */}
      {result && (
        <div className="bg-white rounded-xl shadow p-6 space-y-4">
          <h2 className="font-semibold text-green-900">Import Complete — {result.year}</h2>

          <div className="grid grid-cols-3 gap-4">
            {[
              { label: 'Deliveries', value: result.deliveries_created, color: 'green' },
              { label: 'Payments', value: result.payments_created, color: 'blue' },
              { label: 'Labour Expenses', value: result.labour_expenses_created, color: 'amber' },
            ].map(({ label, value, color }) => (
              <div key={label} className={`bg-${color}-50 rounded-lg p-4 text-center`}>
                <p className={`text-2xl font-bold text-${color}-800`}>{value}</p>
                <p className={`text-xs text-${color}-600 mt-1`}>{label} created</p>
              </div>
            ))}
          </div>

          {result.warnings.length > 0 && (
            <div className="bg-amber-50 border border-amber-200 rounded-lg p-4">
              <p className="text-sm font-semibold text-amber-800 mb-2">
                {result.warnings.length} warning{result.warnings.length > 1 ? 's' : ''}
              </p>
              <ul className="text-xs text-amber-700 space-y-1">
                {result.warnings.map((w, i) => <li key={i}>• {w}</li>)}
              </ul>
            </div>
          )}

          <div className="text-sm text-gray-500 bg-green-50 rounded-lg p-3">
            <strong>Next steps:</strong> Go to <strong>Payments</strong> to review and confirm the imported payments.
            Confirming a payment makes it count toward your income and profitability calculations.
          </div>
        </div>
      )}
    </div>
  );
}
