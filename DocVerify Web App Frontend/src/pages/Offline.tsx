import { useEffect, useState } from 'react';
import { Cloud, CloudOff, RefreshCw, Clock, Database, Wifi, WifiOff } from 'lucide-react';
import { useStore } from '@/hooks/useStore';
import { apiService } from '@/services/api';
import { cn } from '@/lib/utils';
import { BrutalistCard, BrutalistButton, Label } from '@/components/Brutalist';
import type { SyncResult } from '@/types';

export function Offline() {
  const { offlineStatus, fetchOfflineStatus, isOnline } = useStore();
  const [isSyncing, setIsSyncing] = useState(false);
  const [syncResult, setSyncResult] = useState<SyncResult | null>(null);
  const [lastSyncTime, setLastSyncTime] = useState<Date | null>(null);

  useEffect(() => {
    fetchOfflineStatus();
    const interval = setInterval(fetchOfflineStatus, 60000);
    return () => clearInterval(interval);
  }, [fetchOfflineStatus]);

  const handleSync = async () => {
    setIsSyncing(true);
    setSyncResult(null);
    try {
      const result = await apiService.syncNow();
      setSyncResult(result);
      setLastSyncTime(new Date());
      await fetchOfflineStatus();
    } finally {
      setIsSyncing(false);
    }
  };

  const lastSync = lastSyncTime || (offlineStatus?.last_sync ? new Date(offlineStatus.last_sync) : null);

  return (
    <div className="space-y-8">
      {/* Header */}
      <div>
        <Label>LOCAL QUEUE & SYNC</Label>
        <h1 className="text-display text-5xl mt-2">OFFLINE MODE</h1>
      </div>

      {/* Status Cards */}
      <div className="grid grid-cols-3 gap-6">
        <StatusCard 
          title="SYSTEM STATUS" 
          value={isOnline ? 'ONLINE' : 'OFFLINE'} 
          icon={isOnline ? Wifi : WifiOff} 
          ok={isOnline} 
        />
        <StatusCard 
          title="PENDING SYNC" 
          value={String(offlineStatus?.pending_sync || 0)} 
          icon={Database} 
          ok={(offlineStatus?.pending_sync || 0) === 0} 
        />
        <StatusCard 
          title="LAST SYNC" 
          value={lastSync ? lastSync.toLocaleString() : 'NEVER'} 
          icon={Clock} 
          ok={true} 
        />
      </div>

      {/* Sync Section */}
      <BrutalistCard className="p-8">
        <div className="flex items-center justify-between mb-6">
          <div>
            <Label className="block mb-2">SYNCHRONIZATION</Label>
            <p className="font-mono text-sm text-dark-gray">
              Manual sync plus automatic retry every 60 seconds
            </p>
          </div>
          <BrutalistButton 
            variant={isOnline ? 'accent' : 'outline'}
            onClick={handleSync} 
            disabled={isSyncing || !isOnline || (offlineStatus?.pending_sync || 0) === 0}
          >
            {isSyncing ? (
              <><RefreshCw className="w-4 h-4 mr-2 animate-spin" />SYNCING</>
            ) : (
              <><Cloud className="w-4 h-4 mr-2" />SYNC NOW</>
            )}
          </BrutalistButton>
        </div>

        {syncResult && (
          <div className="grid grid-cols-2 gap-6 pt-6 border-t-2 border-light-gray">
            <div>
              <Label className="block mb-2">SYNCED</Label>
              <div className="text-display text-5xl">{syncResult.synced}</div>
            </div>
            <div>
              <Label className="block mb-2">FAILED</Label>
              <div className={cn('text-display text-5xl', syncResult.failed > 0 ? 'text-red-500' : '')}>
                {syncResult.failed}
              </div>
            </div>
          </div>
        )}
      </BrutalistCard>

      {/* Info Cards */}
      <BrutalistCard className="p-8">
        <Label className="block mb-6">HOW IT WORKS</Label>
        <div className="grid grid-cols-3 gap-6">
          <InfoCard 
            icon={CloudOff} 
            title="DETECTION" 
            text="When connectivity drops, documents are queued locally in SQLite." 
          />
          <InfoCard 
            icon={Database} 
            title="STORAGE" 
            text="Queue persists until sync completes successfully." 
          />
          <InfoCard 
            icon={Cloud} 
            title="AUTO SYNC" 
            text="Scheduler retries every 60 seconds when back online." 
          />
        </div>
      </BrutalistCard>
    </div>
  );
}

function StatusCard({ 
  title, 
  value, 
  icon: Icon, 
  ok 
}: { 
  title: string; 
  value: string; 
  icon: React.ElementType; 
  ok: boolean;
}) {
  return (
    <BrutalistCard className="p-6">
      <div className="flex items-start justify-between gap-3">
        <div>
          <Label className="block mb-2">{title}</Label>
          <div className={cn(
            "text-display text-3xl",
            !ok && value !== 'NEVER' && 'text-red-500'
          )}>
            {value}
          </div>
        </div>
        <div className={cn(
          'p-3 border-2 border-near-black',
          ok ? 'bg-cream' : 'bg-red-50'
        )}>
          <Icon size={20} />
        </div>
      </div>
    </BrutalistCard>
  );
}

function InfoCard({ 
  icon: Icon, 
  title, 
  text 
}: { 
  icon: React.ElementType; 
  title: string; 
  text: string;
}) {
  return (
    <div className="border-2 border-light-gray p-6 bg-cream">
      <div className="w-12 h-12 bg-near-black flex items-center justify-center mb-4">
        <Icon className="w-6 h-6 text-cream" />
      </div>
      <Label className="block mb-2">{title}</Label>
      <p className="font-mono text-sm text-dark-gray leading-relaxed">{text}</p>
    </div>
  );
}
