import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api';
import { useAuth } from '../context/AuthContext';

export default function Login() {
  const navigate = useNavigate();
  const { login } = useAuth();

  const [mode, setMode] = useState('login'); // 'login' | 'register'
  const [phone, setPhone] = useState('');
  const [pin, setPin] = useState('');
  const [name, setName] = useState('');
  const [location, setLocation] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleLogin = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const res = await api.post('/api/v1/auth/login', { phone, pin });
      if (res?.status === 'success' && res?.data?.access_token) {
        login(res.data.access_token, res.data.farmer);
        navigate('/dashboard');
      } else {
        setError(res?.detail || res?.message || 'Login failed');
      }
    } catch {
      setError('Network error. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  const handleRegister = async (e) => {
    e.preventDefault();
    setError('');
    if (pin.length < 4 || !/^\d+$/.test(pin)) {
      setError('PIN must be 4–6 digits');
      return;
    }
    setLoading(true);
    try {
      const body = { name, phone, pin };
      if (location) body.location = location;
      const res = await api.post('/api/v1/auth/register', body);
      if (res?.status === 'success' && res?.data?.access_token) {
        login(res.data.access_token, res.data.farmer);
        navigate('/dashboard');
      } else {
        setError(res?.detail || res?.message || 'Registration failed');
      }
    } catch {
      setError('Network error. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-green-900 to-green-700 flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl shadow-2xl w-full max-w-md p-8">
        <div className="text-center mb-8">
          <div className="text-5xl mb-2">🍃</div>
          <h1 className="text-3xl font-bold text-green-900">TeaChain</h1>
          <p className="text-gray-500 text-sm mt-1">Farm Business Intelligence</p>
        </div>

        {error && (
          <div className="mb-4 p-3 bg-red-50 border border-red-200 text-red-700 rounded-lg text-sm">
            {error}
          </div>
        )}

        {mode === 'login' ? (
          <form onSubmit={handleLogin} className="space-y-4">
            <h2 className="text-xl font-semibold text-gray-800">Login</h2>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Phone Number</label>
              <input
                type="tel"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                placeholder="+254700000000"
                className="w-full border border-gray-300 rounded-lg px-4 py-2.5 focus:outline-none focus:ring-2 focus:ring-green-500"
                required
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">PIN</label>
              <input
                type="password"
                inputMode="numeric"
                value={pin}
                onChange={(e) => setPin(e.target.value)}
                placeholder="4–6 digit PIN"
                maxLength={6}
                className="w-full border border-gray-300 rounded-lg px-4 py-2.5 focus:outline-none focus:ring-2 focus:ring-green-500 tracking-widest text-xl text-center"
                required
              />
            </div>
            <button
              type="submit"
              disabled={loading}
              className="w-full bg-green-600 hover:bg-green-700 text-white font-semibold py-2.5 rounded-lg transition-colors disabled:opacity-50"
            >
              {loading ? 'Logging in...' : 'Login'}
            </button>
            <button
              type="button"
              onClick={() => { setMode('register'); setError(''); setPin(''); }}
              className="w-full text-sm text-gray-500 hover:text-gray-700"
            >
              New farmer? Register here
            </button>
          </form>
        ) : (
          <form onSubmit={handleRegister} className="space-y-4">
            <h2 className="text-xl font-semibold text-gray-800">Register</h2>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Full Name</label>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Your full name"
                className="w-full border border-gray-300 rounded-lg px-4 py-2.5 focus:outline-none focus:ring-2 focus:ring-green-500"
                required
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Phone Number</label>
              <input
                type="tel"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                placeholder="+254700000000"
                className="w-full border border-gray-300 rounded-lg px-4 py-2.5 focus:outline-none focus:ring-2 focus:ring-green-500"
                required
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Location <span className="text-gray-400">(optional)</span></label>
              <input
                type="text"
                value={location}
                onChange={(e) => setLocation(e.target.value)}
                placeholder="e.g. Kericho"
                className="w-full border border-gray-300 rounded-lg px-4 py-2.5 focus:outline-none focus:ring-2 focus:ring-green-500"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Create PIN</label>
              <input
                type="password"
                inputMode="numeric"
                value={pin}
                onChange={(e) => setPin(e.target.value)}
                placeholder="4–6 digits"
                maxLength={6}
                className="w-full border border-gray-300 rounded-lg px-4 py-2.5 focus:outline-none focus:ring-2 focus:ring-green-500 tracking-widest text-xl text-center"
                required
              />
              <p className="text-xs text-gray-400 mt-1">Use 4 to 6 numeric digits only</p>
            </div>
            <button
              type="submit"
              disabled={loading}
              className="w-full bg-green-600 hover:bg-green-700 text-white font-semibold py-2.5 rounded-lg transition-colors disabled:opacity-50"
            >
              {loading ? 'Registering...' : 'Register'}
            </button>
            <button
              type="button"
              onClick={() => { setMode('login'); setError(''); setPin(''); }}
              className="w-full text-sm text-gray-500 hover:text-gray-700"
            >
              Already have an account? Login
            </button>
          </form>
        )}

        {/* OTP-based auth — commented out, enable when Africa's Talking is configured
        Login flow (OTP):
          1. POST /api/v1/auth/request-otp { phone } → OTP sent via AT SMS
          2. POST /api/v1/auth/verify-otp { phone, otp } → returns JWT

        Register flow (OTP):
          1. POST /api/v1/auth/register { name, phone } → create account
          2. POST /api/v1/auth/request-otp { phone } → OTP sent
          3. POST /api/v1/auth/verify-otp { phone, otp } → returns JWT

        To enable:
          - Set AT_API_KEY and AT_USERNAME in backend/.env
          - Uncomment OTP routes in backend/app/api/v1/routes/auth.py
          - Restore OTP form below in place of PIN form above
        */}
      </div>
    </div>
  );
}
