import React, { useEffect, useState } from 'react';
import { api, formatDate } from '../api';

const STATUS_COLORS = {
  processed: 'bg-green-100 text-green-800',
  unprocessed: 'bg-amber-100 text-amber-800',
  failed: 'bg-red-100 text-red-700',
  unknown: 'bg-gray-100 text-gray-600',
};

const TYPE_COLORS = {
  delivery: 'bg-blue-100 text-blue-800',
  payment: 'bg-purple-100 text-purple-800',
  unknown: 'bg-gray-100 text-gray-500',
};

export default function SmsInbox() {
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(true);
  const [expanded, setExpanded] = useState(null);

  const load = () =>
    api.get('/api/v1/sms/unprocessed')
      .then((r) => setMessages(r?.data || []))
      .finally(() => setLoading(false));

  useEffect(() => { load(); }, []);

  if (loading) return <div className="text-green-700 p-8">Loading SMS inbox...</div>;

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold text-green-900">SMS Inbox</h1>
        <p className="text-gray-500 text-sm">Incoming SMS from factories — unprocessed and failed messages</p>
      </div>

      <div className="bg-blue-50 border border-blue-200 rounded-lg p-4 text-sm text-blue-800">
        <p className="font-semibold mb-1">How SMS integration works</p>
        <p>When a factory sends you an SMS, Africa's Talking forwards it to the TeaChain webhook. The system matches the sender number to a factory you've registered, then automatically creates a Delivery or Payment record. Unrecognised senders appear here for review.</p>
      </div>

      {messages.length === 0 ? (
        <div className="bg-white rounded-lg shadow p-12 text-center text-gray-400">
          <p className="text-lg mb-2">No unprocessed messages</p>
          <p className="text-sm">All incoming SMS have been parsed successfully, or no messages have arrived yet.</p>
        </div>
      ) : (
        <div className="space-y-3">
          {messages.map((msg) => (
            <div key={msg.id} className="bg-white rounded-lg shadow p-4">
              <div className="flex items-start justify-between gap-4">
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap mb-1">
                    <span className="font-mono text-sm font-medium">{msg.sender_number}</span>
                    <span className={`px-2 py-0.5 rounded text-xs font-medium ${STATUS_COLORS[msg.status] || STATUS_COLORS.unknown}`}>
                      {msg.status}
                    </span>
                    {msg.parsed_type && (
                      <span className={`px-2 py-0.5 rounded text-xs font-medium ${TYPE_COLORS[msg.parsed_type] || TYPE_COLORS.unknown}`}>
                        {msg.parsed_type}
                      </span>
                    )}
                    <span className="text-xs text-gray-400">{formatDate(msg.received_at)}</span>
                  </div>
                  <p className={`text-sm text-gray-700 ${expanded === msg.id ? '' : 'line-clamp-2'}`}>
                    {msg.message_body}
                  </p>
                </div>
                <button
                  onClick={() => setExpanded(expanded === msg.id ? null : msg.id)}
                  className="text-xs text-green-600 hover:underline whitespace-nowrap flex-shrink-0"
                >
                  {expanded === msg.id ? 'Collapse' : 'Expand'}
                </button>
              </div>

              {msg.status === 'unprocessed' && msg.parsed_type === 'unknown' && (
                <div className="mt-3 pt-3 border-t">
                  <p className="text-xs text-amber-700">
                    Sender not matched to any registered factory. To auto-parse messages from this sender,
                    go to <strong>Factories</strong> and set the SMS number to <strong>{msg.sender_number}</strong>.
                  </p>
                </div>
              )}
              {msg.status === 'failed' && (
                <div className="mt-3 pt-3 border-t">
                  <p className="text-xs text-red-600">
                    Parsing failed — could not extract delivery kilos or payment amount from this message.
                    You can enter the data manually in Deliveries or Payments.
                  </p>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      <div className="bg-white rounded-lg shadow p-4">
        <h2 className="font-semibold text-gray-700 mb-3">Test SMS Parsing</h2>
        <p className="text-sm text-gray-500 mb-3">Send a test message to see how the parser handles it. Paste example factory SMS below.</p>
        <TestParser onDone={load} />
      </div>
    </div>
  );
}

function TestParser({ onDone }) {
  const [sender, setSender] = useState('');
  const [body, setBody] = useState('');
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);

  const run = async (e) => {
    e.preventDefault();
    setLoading(true);
    setResult(null);
    // POST to webhook as form data (Africa's Talking format)
    const formData = new URLSearchParams();
    formData.append('from', sender);
    formData.append('text', body);
    formData.append('to', 'TeaChain');
    formData.append('date', new Date().toISOString());

    try {
      const res = await fetch(`${import.meta.env.VITE_API_URL || 'http://localhost:8001'}/api/v1/sms/webhook`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        body: formData.toString(),
      });
      const json = await res.json();
      setResult(json);
      onDone();
    } catch (e) {
      setResult({ error: e.message });
    } finally {
      setLoading(false);
    }
  };

  return (
    <form onSubmit={run} className="space-y-3">
      <input required placeholder="Sender (e.g. KAPCHORUA or +254700000000)" value={sender}
        onChange={(e) => setSender(e.target.value)}
        className="w-full border rounded-lg px-3 py-2 text-sm font-mono" />
      <textarea required placeholder={`Paste SMS body, e.g.:\nDear Farmer, your delivery of 23.5 kg has been received at Kapchorua Factory on 15/03/2026.`}
        value={body} onChange={(e) => setBody(e.target.value)}
        className="w-full border rounded-lg px-3 py-2 text-sm" rows={3} />
      <button type="submit" disabled={loading}
        className="bg-green-600 hover:bg-green-700 text-white px-4 py-2 rounded-lg text-sm font-medium disabled:opacity-50">
        {loading ? 'Parsing...' : 'Test Parse'}
      </button>
      {result && (
        <div className={`p-3 rounded-lg text-sm ${result.status === 'success' ? 'bg-green-50 text-green-800' : 'bg-red-50 text-red-700'}`}>
          <p className="font-medium">{result.message || result.error || JSON.stringify(result)}</p>
        </div>
      )}
    </form>
  );
}
