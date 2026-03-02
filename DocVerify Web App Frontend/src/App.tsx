import { useEffect } from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { StoreProvider, useStore } from '@/hooks/useStore';
import { Layout } from '@/components/Layout';
import { Dashboard } from '@/pages/Dashboard';
import { Queue } from '@/pages/Queue';
import { Analytics } from '@/pages/Analytics';
import { Offline } from '@/pages/Offline';
import { Settings } from '@/pages/Settings';
import { DigitalWallet } from '@/pages/DigitalWallet';
import { Profile } from '@/pages/Profile';
import { AdminMismatchReview } from '@/pages/AdminMismatchReview';
import './App.css';

function AppContent() {
  const { checkConnection } = useStore();

  useEffect(() => {
    checkConnection();
  }, [checkConnection]);

  return (
    <Layout>
      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/profile" element={<Profile />} />
        <Route path="/queue" element={<Queue />} />
        <Route path="/analytics" element={<Analytics />} />
        <Route path="/offline" element={<Offline />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="/digital-wallet" element={<DigitalWallet />} />
        <Route path="/admin/mismatches" element={<AdminMismatchReview />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Layout>
  );
}

function App() {
  return (
    <StoreProvider>
      <BrowserRouter>
        <AppContent />
      </BrowserRouter>
    </StoreProvider>
  );
}

export default App;
