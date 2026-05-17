import React, { useState } from 'react';
import { Outlet, NavLink, useNavigate, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';

const NAV_GROUPS = [
  {
    label: null, // no header — top-level
    items: [
      { to: '/dashboard', label: 'Dashboard', icon: '◉' },
    ],
  },
  {
    label: 'Farm Records',
    items: [
      { to: '/fields',    label: 'Fields',     icon: '⬡' },
      { to: '/factories', label: 'Factories',  icon: '🏭' },
      { to: '/deliveries',label: 'Deliveries', icon: '↑' },
      { to: '/payments',  label: 'Payments',   icon: 'KES' },
      { to: '/deduction-templates', label: 'Deductions', icon: '−' },
    ],
  },
  {
    label: 'Inputs & Costs',
    items: [
      { to: '/inventory', label: 'Inventory',  icon: '⊞' },
      { to: '/expenses',  label: 'Expenses',   icon: '₂' },
    ],
  },
  {
    label: 'Field Activities',
    items: [
      { to: '/pruning',    label: 'Pruning',    icon: '✂' },
      { to: '/fertilizer', label: 'Fertilizer', icon: '⊕' },
    ],
  },
  {
    label: 'Analytics',
    items: [
      { to: '/profitability', label: 'Profitability', icon: '↗' },
      { to: '/weather',       label: 'Weather',       icon: '☁' },
      { to: '/forecast',      label: 'Forecast',      icon: '◈' },
      { to: '/reports',       label: 'Reports',       icon: '≡' },
    ],
  },
  {
    label: 'Data',
    items: [
      { to: '/sms-inbox', label: 'SMS Inbox',     icon: '✉' },
      { to: '/import',    label: 'Import Excel',  icon: '⬆' },
      { to: '/settings',  label: 'Settings',      icon: '⚙' },
    ],
  },
];

function NavGroup({ group, onClose }) {
  const location = useLocation();
  const isAnyActive = group.items.some(i => location.pathname.startsWith(i.to));
  const [open, setOpen] = useState(isAnyActive || !group.label);

  if (!group.label) {
    return (
      <div className="mb-1">
        {group.items.map(item => (
          <NavLink
            key={item.to}
            to={item.to}
            onClick={onClose}
            className={({ isActive }) =>
              `flex items-center gap-2 px-3 py-2 text-sm rounded-md mx-2 transition-colors ${
                isActive ? 'bg-green-700 text-white font-semibold' : 'text-green-100 hover:bg-green-800'
              }`
            }
          >
            <span className="w-4 text-center text-xs opacity-70">{item.icon}</span>
            {item.label}
          </NavLink>
        ))}
      </div>
    );
  }

  return (
    <div className="mb-1">
      <button
        onClick={() => setOpen(!open)}
        className={`w-full flex items-center justify-between px-3 py-1.5 mx-0 text-xs font-semibold uppercase tracking-wider transition-colors ${
          isAnyActive ? 'text-green-300' : 'text-green-400 hover:text-green-200'
        }`}
      >
        <span>{group.label}</span>
        <span className="text-green-500 text-xs">{open ? '▾' : '▸'}</span>
      </button>
      {open && (
        <div>
          {group.items.map(item => (
            <NavLink
              key={item.to}
              to={item.to}
              onClick={onClose}
              className={({ isActive }) =>
                `flex items-center gap-2 px-3 py-1.5 text-sm rounded-md mx-2 transition-colors ${
                  isActive ? 'bg-green-700 text-white font-semibold' : 'text-green-100 hover:bg-green-800'
                }`
              }
            >
              <span className="w-4 text-center text-xs opacity-60">{item.icon}</span>
              {item.label}
            </NavLink>
          ))}
        </div>
      )}
    </div>
  );
}

export default function Layout() {
  const { farmer, logout } = useAuth();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);

  const doLogout = () => { logout(); navigate('/login'); };

  return (
    <div className="flex h-screen bg-gray-50">
      {open && (
        <div className="fixed inset-0 bg-black bg-opacity-50 z-20 md:hidden" onClick={() => setOpen(false)} />
      )}

      <aside className={`bg-green-900 text-white w-52 flex-shrink-0 flex flex-col fixed md:static h-full z-30 transition-transform duration-200 ${
        open ? 'translate-x-0' : '-translate-x-full md:translate-x-0'
      }`}>
        <div className="px-4 py-3 border-b border-green-800">
          <div className="font-bold text-lg text-white">🍃 TeaChain</div>
          <div className="text-green-400 text-xs mt-0.5">Farm Intelligence</div>
        </div>

        <nav className="flex-1 overflow-y-auto py-3 space-y-1">
          {NAV_GROUPS.map((group, i) => (
            <NavGroup key={i} group={group} onClose={() => setOpen(false)} />
          ))}
        </nav>

        <div className="p-3 border-t border-green-800">
          <p className="text-sm font-medium text-white truncate">{farmer?.name || '—'}</p>
          <p className="text-xs text-green-400 truncate">{farmer?.phone}</p>
          <button onClick={doLogout} className="mt-2 text-xs text-green-400 hover:text-white transition-colors">
            Sign out
          </button>
        </div>
      </aside>

      <div className="flex-1 flex flex-col overflow-hidden">
        <header className="bg-white border-b px-4 py-3 flex items-center md:hidden">
          <button onClick={() => setOpen(!open)} className="text-green-900 text-xl mr-3 font-bold">☰</button>
          <span className="font-bold text-green-900">🍃 TeaChain</span>
        </header>
        <main className="flex-1 overflow-y-auto p-4 md:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
