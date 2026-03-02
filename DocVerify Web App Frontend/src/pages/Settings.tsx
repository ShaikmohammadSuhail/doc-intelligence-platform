import { useState } from 'react';
import { Settings2, Server, User, Save, Activity, Database, Brain, HardDrive, CheckCircle2, XCircle, RefreshCw } from 'lucide-react';
import { useStore } from '@/hooks/useStore';
import { apiService } from '@/services/api';
import { cn } from '@/lib/utils';
import { BrutalistCard, BrutalistButton, Label } from '@/components/Brutalist';

export function Settings() {
  const { settings, updateSettings, addNotification } = useStore();
  const [apiUrl, setApiUrl] = useState(settings.apiBaseUrl);
  const [operatorId, setOperatorId] = useState(settings.defaultOperatorId);
  const [healthStatus, setHealthStatus] = useState<any | null>(null);
  const [isCheckingHealth, setIsCheckingHealth] = useState(false);

  const handleSave = () => {
    updateSettings({ apiBaseUrl: apiUrl, defaultOperatorId: operatorId });
    addNotification({ type: 'success', message: 'Settings saved' });
  };

  const checkHealth = async () => {
    setIsCheckingHealth(true);
    try {
      const status = await apiService.getHealth();
      setHealthStatus(status);
    } catch {
      addNotification({ type: 'error', message: 'Failed to check health' });
    } finally {
      setIsCheckingHealth(false);
    }
  };

  const checks = healthStatus?.checks || {};
  const overall = healthStatus?.status || healthStatus?.overall;

  return (
    <div className="space-y-8">
      {/* Header */}
      <div>
        <Label>SYSTEM CONFIGURATION</Label>
        <h1 className="text-display text-5xl mt-2">SETTINGS</h1>
      </div>

      {/* Configuration */}
      <BrutalistCard className="p-8">
        <div className="flex items-center gap-3 mb-8">
          <div className="w-12 h-12 bg-near-black flex items-center justify-center">
            <Settings2 className="w-6 h-6 text-cream" />
          </div>
          <div>
            <Label className="block">CONFIGURATION</Label>
            <p className="font-mono text-sm text-dark-gray">Frontend defaults and API endpoints</p>
          </div>
        </div>

        <div className="space-y-6 max-w-2xl">
          <div>
            <Label className="block mb-2">API BASE URL</Label>
            <div className="relative">
              <Server className="w-5 h-5 absolute left-4 top-1/2 -translate-y-1/2 text-dark-gray" />
              <input 
                className="w-full bg-cream border-2 border-near-black px-4 py-3 pl-12 font-mono text-sm shadow-[4px_4px_0px_0px_#E0E0E0] focus:outline-none focus:shadow-[2px_2px_0px_0px_#0066FF] focus:border-accent transition-all duration-150"
                value={apiUrl} 
                onChange={(e) => setApiUrl(e.target.value)} 
              />
            </div>
          </div>
          
          <div>
            <Label className="block mb-2">DEFAULT OPERATOR ID</Label>
            <div className="relative">
              <User className="w-5 h-5 absolute left-4 top-1/2 -translate-y-1/2 text-dark-gray" />
              <input 
                className="w-full bg-cream border-2 border-near-black px-4 py-3 pl-12 font-mono text-sm shadow-[4px_4px_0px_0px_#E0E0E0] focus:outline-none focus:shadow-[2px_2px_0px_0px_#0066FF] focus:border-accent transition-all duration-150"
                value={operatorId} 
                onChange={(e) => setOperatorId(e.target.value)} 
              />
            </div>
          </div>
          
          <BrutalistButton variant="accent" onClick={handleSave}>
            <Save className="w-4 h-4 mr-2" />
            SAVE SETTINGS
          </BrutalistButton>
        </div>
      </BrutalistCard>

      {/* Health Check */}
      <BrutalistCard className="p-8">
        <div className="flex items-center justify-between mb-8">
          <div className="flex items-center gap-3">
            <div className="w-12 h-12 bg-near-black flex items-center justify-center">
              <Activity className="w-6 h-6 text-cream" />
            </div>
            <div>
              <Label className="block">SYSTEM HEALTH</Label>
              <p className="font-mono text-sm text-dark-gray">Backend service status</p>
            </div>
          </div>
          <BrutalistButton 
            variant="outline" 
            onClick={checkHealth} 
            disabled={isCheckingHealth}
          >
            <RefreshCw className={cn('w-4 h-4 mr-2', isCheckingHealth && 'animate-spin')} />
            CHECK HEALTH
          </BrutalistButton>
        </div>

        {overall && (
          <div className="mb-8 pb-8 border-b-2 border-light-gray">
            <Label className="block mb-2">OVERALL STATUS</Label>
            <div className={cn(
              'text-display text-4xl uppercase',
              overall === 'healthy' && 'text-accent',
              overall === 'degraded' && 'text-amber-600',
              overall === 'unhealthy' && 'text-red-500'
            )}>
              {String(overall)}
            </div>
          </div>
        )}

        {isCheckingHealth && (
          <div className="font-mono text-sm text-dark-gray uppercase tracking-wider">
            Checking system health...
          </div>
        )}

        {checks && Object.keys(checks).length > 0 && (
          <div className="grid grid-cols-2 gap-6">
            <HealthCard 
              title="SUPABASE" 
              icon={Database} 
              ok={Boolean(checks.supabase?.ok)} 
              detail={checks.supabase?.latency_ms ? `${checks.supabase.latency_ms} ms` : ''} 
            />
            <HealthCard 
              title="OCR ENGINE" 
              icon={Activity} 
              ok={Boolean(checks.ocr_engine?.ok)} 
              detail={checks.ocr_engine?.engine || ''} 
            />
            <HealthCard 
              title="DISK" 
              icon={HardDrive} 
              ok={Boolean(checks.disk_write?.ok)} 
              detail={checks.disk_write?.free_gb ? `${checks.disk_write.free_gb} GB free` : ''} 
            />
            <HealthCard 
              title="GROQ" 
              icon={Brain} 
              ok={Boolean(checks.groq?.ok)} 
              detail={checks.groq?.key_configured ? 'Key configured' : 'Missing key'} 
            />
          </div>
        )}
      </BrutalistCard>
    </div>
  );
}

function HealthCard({ 
  title, 
  icon: Icon, 
  ok, 
  detail 
}: { 
  title: string; 
  icon: React.ElementType; 
  ok: boolean; 
  detail: string;
}) {
  return (
    <div className="border-2 border-light-gray p-6 bg-cream">
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-3">
          <Icon size={20} />
          <Label className="m-0">{title}</Label>
        </div>
        {ok ? (
          <CheckCircle2 size={20} className="text-accent" />
        ) : (
          <XCircle size={20} className="text-red-500" />
        )}
      </div>
      <p className="font-mono text-sm text-dark-gray">{detail || (ok ? 'OPERATIONAL' : 'FAILED')}</p>
    </div>
  );
}
