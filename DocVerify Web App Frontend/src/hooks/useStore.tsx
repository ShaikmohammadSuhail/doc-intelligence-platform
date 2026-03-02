import React, { createContext, useContext, useState, useCallback, useEffect } from 'react';
import type {
  VerificationResult,
  QueueItem,
  AnalyticsData,
  OfflineStatus,
  HealthStatus,
  Settings,
} from '@/types';
import { apiService } from '@/services/api';

interface StoreState {
  // Settings
  settings: Settings;
  updateSettings: (settings: Partial<Settings>) => void;

  // Connection status
  isOnline: boolean;
  setIsOnline: (online: boolean) => void;
  checkConnection: () => Promise<void>;

  // Dashboard stats
  stats: {
    totalVerified: number;
    totalAutoApproved: number;
    totalUnderReview: number;
    totalFlagged: number;
  };
  updateStats: (queue: QueueItem[]) => void;

  // Queue
  queue: QueueItem[];
  setQueue: (queue: QueueItem[]) => void;
  fetchQueue: () => Promise<void>;
  pendingCount: number;

  // Current verification
  currentVerification: VerificationResult | null;
  setCurrentVerification: (result: VerificationResult | null) => void;

  // Offline status
  offlineStatus: OfflineStatus | null;
  fetchOfflineStatus: () => Promise<void>;

  // Health status
  healthStatus: HealthStatus | null;
  fetchHealthStatus: () => Promise<void>;

  // Analytics
  analytics: AnalyticsData | null;
  fetchAnalytics: () => Promise<void>;

  // Notifications
  notifications: Notification[];
  addNotification: (notification: Omit<Notification, 'id'>) => void;
  removeNotification: (id: string) => void;

  // Loading states
  isLoading: boolean;
  setIsLoading: (loading: boolean) => void;
}

interface Notification {
  id: string;
  type: 'success' | 'error' | 'warning' | 'info';
  message: string;
  duration?: number;
}

const StoreContext = createContext<StoreState | undefined>(undefined);

export function StoreProvider({ children }: { children: React.ReactNode }) {
  // Settings
  const [settings, setSettingsState] = useState<Settings>(() => ({
    apiBaseUrl: import.meta.env.VITE_API_BASE_URL || localStorage.getItem('apiBaseUrl') || 'http://localhost:8000',
    defaultOperatorId: localStorage.getItem('defaultOperatorId') || 'op1',
  }));

  const updateSettings = useCallback((newSettings: Partial<Settings>) => {
    setSettingsState((prev) => {
      const updated = { ...prev, ...newSettings };
      if (newSettings.apiBaseUrl) {
        localStorage.setItem('apiBaseUrl', newSettings.apiBaseUrl);
        apiService.updateBaseUrl(newSettings.apiBaseUrl);
      }
      if (newSettings.defaultOperatorId) {
        localStorage.setItem('defaultOperatorId', newSettings.defaultOperatorId);
      }
      return updated;
    });
  }, []);

  // Connection status
  const [isOnline, setIsOnline] = useState(true);

  const checkConnection = useCallback(async () => {
    try {
      const reachable = await apiService.isReachable();
      setIsOnline(reachable);
    } catch {
      setIsOnline(false);
    }
  }, []);

  // Stats
  const [stats, setStats] = useState({
    totalVerified: 0,
    totalAutoApproved: 0,
    totalUnderReview: 0,
    totalFlagged: 0,
  });

  const updateStats = useCallback((queue: QueueItem[]) => {
    const safeQueue = queue || [];
    setStats({
      totalVerified: safeQueue.length,
      totalAutoApproved: safeQueue.filter((item) => item.status === 'auto_approved').length,
      totalUnderReview: safeQueue.filter((item) => item.status === 'review').length,
      totalFlagged: safeQueue.filter((item) => item.status === 'flagged').length,
    });
  }, []);

  // Queue
  const [queue, setQueue] = useState<QueueItem[]>([]);

  const fetchQueue = useCallback(async () => {
    try {
      const queueData = await apiService.getQueue();
      setQueue(queueData);
      updateStats(queueData);
    } catch (error) {
      console.error('Failed to fetch queue:', error);
      addNotification({
        type: 'error',
        message: 'Failed to fetch queue',
      });
    }
  }, [updateStats]);

  const pendingCount = queue.filter(
    (item) => item.status === 'pending' || item.status === 'review'
  ).length;

  // Current verification
  const [currentVerification, setCurrentVerification] = useState<VerificationResult | null>(null);

  // Offline status
  const [offlineStatus, setOfflineStatus] = useState<OfflineStatus | null>(null);

  const fetchOfflineStatus = useCallback(async () => {
    try {
      const data = await apiService.getOfflineStatus();
      setOfflineStatus(data);
    } catch (error) {
      console.error('Failed to fetch offline status:', error);
    }
  }, []);

  // Health status
  const [healthStatus, setHealthStatus] = useState<HealthStatus | null>(null);

  const fetchHealthStatus = useCallback(async () => {
    try {
      const data = await apiService.getHealth();
      setHealthStatus(data);
    } catch (error) {
      console.error('Failed to fetch health status:', error);
      setHealthStatus(null);
    }
  }, []);

  // Analytics
  const [analytics, setAnalytics] = useState<AnalyticsData | null>(null);

  const fetchAnalytics = useCallback(async () => {
    try {
      // We'll derive analytics from the queue data
      const queueData = await apiService.getQueue();
      
      const statusBreakdown: Record<string, number> = {};
      const documentTypes: Record<string, number> = {};
      const ocrConfidenceTrend: { date: string; confidence: number }[] = [];
      const authenticityChecks = [
        { check: 'Blur', passed: 0, failed: 0 },
        { check: 'ELA', passed: 0, failed: 0 },
        { check: 'Hologram', passed: 0, failed: 0 },
        { check: 'Moire', passed: 0, failed: 0 },
        { check: 'QR', passed: 0, failed: 0 },
      ];

      queueData.forEach((item: QueueItem) => {
        // Status breakdown
        statusBreakdown[item.status] = (statusBreakdown[item.status] || 0) + 1;
        
        // Document types
        documentTypes[item.document_type] = (documentTypes[item.document_type] || 0) + 1;
        
        // OCR confidence trend
        ocrConfidenceTrend.push({
          date: item.created_at,
          confidence: item.ocr_confidence,
        });

        // Authenticity checks
        if (item.blur_status === 'sharp') {
          authenticityChecks[0].passed++;
        } else {
          authenticityChecks[0].failed++;
        }
        if (item.qr_authentic) {
          authenticityChecks[4].passed++;
        } else {
          authenticityChecks[4].failed++;
        }
      });

      const totalProcessed = queueData.length;
      const approvedCount = statusBreakdown['approved'] || 0;
      const autoApprovedCount = statusBreakdown['auto_approved'] || 0;
      const approvalRate = totalProcessed > 0 
        ? ((approvedCount + autoApprovedCount) / totalProcessed) * 100 
        : 0;
      const avgOcrConfidence = totalProcessed > 0
        ? queueData.reduce((sum: number, item: QueueItem) => sum + item.ocr_confidence, 0) / totalProcessed
        : 0;
      const autoApprovedPercentage = totalProcessed > 0
        ? (autoApprovedCount / totalProcessed) * 100
        : 0;
      const fraudDetections = (statusBreakdown['flagged'] || 0) + (statusBreakdown['rejected'] || 0);

      setAnalytics({
        total_processed: totalProcessed,
        approval_rate: parseFloat(approvalRate.toFixed(1)),
        avg_ocr_confidence: parseFloat(avgOcrConfidence.toFixed(1)),
        auto_approved_percentage: parseFloat(autoApprovedPercentage.toFixed(1)),
        fraud_detections: fraudDetections,
        status_breakdown: statusBreakdown,
        document_types: documentTypes,
        ocr_confidence_trend: ocrConfidenceTrend.slice(-30), // Last 30 items
        authenticity_checks: authenticityChecks,
      });
    } catch (error) {
      console.error('Failed to fetch analytics:', error);
    }
  }, []);

  // Notifications
  const [notifications, setNotifications] = useState<Notification[]>([]);

  const addNotification = useCallback((notification: Omit<Notification, 'id'>) => {
    const id = Math.random().toString(36).substring(7);
    const newNotification = { ...notification, id };
    setNotifications((prev) => [...prev, newNotification]);

    if (notification.duration !== 0) {
      setTimeout(() => {
        removeNotification(id);
      }, notification.duration || 5000);
    }
  }, []);

  const removeNotification = useCallback((id: string) => {
    setNotifications((prev) => prev.filter((n) => n.id !== id));
  }, []);

  // Loading state
  const [isLoading, setIsLoading] = useState(false);

  // Initial connection check
  useEffect(() => {
    checkConnection();
    const interval = setInterval(checkConnection, 30000);
    return () => clearInterval(interval);
  }, [checkConnection]);

  // Auto-refresh queue
  useEffect(() => {
    if (isOnline) {
      fetchQueue();
      const interval = setInterval(fetchQueue, 30000);
      return () => clearInterval(interval);
    }
  }, [isOnline, fetchQueue]);

  const value: StoreState = {
    settings,
    updateSettings,
    isOnline,
    setIsOnline,
    checkConnection,
    stats,
    updateStats,
    queue,
    setQueue,
    fetchQueue,
    pendingCount,
    currentVerification,
    setCurrentVerification,
    offlineStatus,
    fetchOfflineStatus,
    healthStatus,
    fetchHealthStatus,
    analytics,
    fetchAnalytics,
    notifications,
    addNotification,
    removeNotification,
    isLoading,
    setIsLoading,
  };

  return <StoreContext.Provider value={value}>{children}</StoreContext.Provider>;
}

export function useStore() {
  const context = useContext(StoreContext);
  if (context === undefined) {
    throw new Error('useStore must be used within a StoreProvider');
  }
  return context;
}
