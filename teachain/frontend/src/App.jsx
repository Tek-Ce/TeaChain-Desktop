import React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import Layout from './components/Layout';
import Login from './pages/Login';
import Dashboard from './pages/Dashboard';
import Fields from './pages/Fields';
import FieldDetail from './pages/FieldDetail';
import Factories from './pages/Factories';
import Deliveries from './pages/Deliveries';
import Payments from './pages/Payments';
import Inventory from './pages/Inventory';
import Expenses from './pages/Expenses';
import Profitability from './pages/Profitability';
import Pruning from './pages/Pruning';
import FertilizerAnalysis from './pages/FertilizerAnalysis';
import Weather from './pages/Weather';
import Forecast from './pages/Forecast';
import Reports from './pages/Reports';
import SmsInbox from './pages/SmsInbox';
import DeductionTemplates from './pages/DeductionTemplates';
import ImportExcel from './pages/ImportExcel';
import Settings from './pages/Settings';

function PrivateRoute({ children }) {
  const { isAuthenticated } = useAuth();
  return isAuthenticated ? children : <Navigate to="/login" replace />;
}

function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/" element={<PrivateRoute><Layout /></PrivateRoute>}>
        <Route index element={<Navigate to="/dashboard" replace />} />
        <Route path="dashboard" element={<Dashboard />} />
        <Route path="fields" element={<Fields />} />
        <Route path="fields/:id" element={<FieldDetail />} />
        <Route path="factories" element={<Factories />} />
        <Route path="deliveries" element={<Deliveries />} />
        <Route path="payments" element={<Payments />} />
        <Route path="inventory" element={<Inventory />} />
        <Route path="expenses" element={<Expenses />} />
        <Route path="profitability" element={<Profitability />} />
        <Route path="pruning" element={<Pruning />} />
        <Route path="fertilizer" element={<FertilizerAnalysis />} />
        <Route path="weather" element={<Weather />} />
        <Route path="forecast" element={<Forecast />} />
        <Route path="reports" element={<Reports />} />
        <Route path="sms-inbox" element={<SmsInbox />} />
        <Route path="deduction-templates" element={<DeductionTemplates />} />
        <Route path="import" element={<ImportExcel />} />
        <Route path="settings" element={<Settings />} />
      </Route>
    </Routes>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <AppRoutes />
      </BrowserRouter>
    </AuthProvider>
  );
}
