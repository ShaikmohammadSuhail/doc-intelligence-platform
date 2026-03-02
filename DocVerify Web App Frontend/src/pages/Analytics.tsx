import React, { useEffect } from 'react';
import { PieChart, Pie, Cell, ResponsiveContainer, LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, BarChart, Bar, Legend } from 'recharts';
import { useStore } from '@/hooks/useStore';
import { BrutalistCard, Label } from '@/components/Brutalist';
import { cn } from '@/lib/utils';

const COLORS = ['#1A1A1A', '#0066FF', '#4A4A4A', '#FF3333', '#2D5016'];

export function Analytics() {
  const { analytics, fetchAnalytics } = useStore();

  useEffect(() => {
    fetchAnalytics();
  }, [fetchAnalytics]);

  const statusData = analytics ? Object.entries(analytics.status_breakdown || {}).map(([name, value]) => ({ 
    name: name.replace(/_/g, ' ').toUpperCase(), 
    value 
  })) : [];
  
  const typeData = analytics ? Object.entries(analytics.document_types || {}).map(([name, value]) => ({ 
    name: name.toUpperCase(), 
    value 
  })) : [];
  
  const confidenceData = analytics?.ocr_confidence_trend?.map((item: any) => ({ 
    date: new Date(item.date).toLocaleDateString('en-US', { month: 'short', day: 'numeric' }), 
    confidence: Math.round(item.confidence) 
  })) || [];
  
  const authenticityData = analytics?.authenticity_checks?.map((check: any) => ({ 
    name: check.check.toUpperCase(), 
    passed: check.passed, 
    failed: check.failed 
  })) || [];

  return (
    <div className="space-y-8">
      {/* Header */}
      <div>
        <Label>OPERATIONAL METRICS</Label>
        <h1 className="text-display text-5xl mt-2">ANALYTICS</h1>
      </div>

      {/* Metrics */}
      <div className="grid grid-cols-5 gap-6">
        <MetricCard 
          label="TOTAL PROCESSED" 
          value={String(analytics?.total_processed || 0)} 
        />
        <MetricCard 
          label="APPROVAL RATE" 
          value={`${(analytics?.approval_rate || 0).toFixed(1)}%`} 
        />
        <MetricCard 
          label="AVG OCR CONF" 
          value={`${(analytics?.avg_ocr_confidence || 0).toFixed(1)}%`} 
        />
        <MetricCard 
          label="AUTO-APPROVED" 
          value={`${(analytics?.auto_approved_percentage || 0).toFixed(1)}%`} 
        />
        <MetricCard 
          label="FRAUD DETECTED" 
          value={String(analytics?.fraud_detections || 0)} 
          variant="danger"
        />
      </div>

      {/* Charts */}
      <div className="grid grid-cols-2 gap-6">
        <BrutalistCard className="p-6">
          <Label className="block mb-6">STATUS BREAKDOWN</Label>
          <ResponsiveContainer width="100%" height={280}>
            <PieChart>
              <Pie 
                data={statusData} 
                dataKey="value" 
                nameKey="name" 
                outerRadius={95}
                stroke="#F5F5F0"
                strokeWidth={2}
              >
                {statusData.map((_, i) => (
                  <Cell key={i} fill={COLORS[i % COLORS.length]} />
                ))}
              </Pie>
              <Tooltip 
                contentStyle={{ 
                  backgroundColor: '#F5F5F0', 
                  border: '2px solid #1A1A1A',
                  fontFamily: 'IBM Plex Mono',
                  fontSize: '12px'
                }}
              />
            </PieChart>
          </ResponsiveContainer>
        </BrutalistCard>

        <BrutalistCard className="p-6">
          <Label className="block mb-6">DOCUMENT TYPES</Label>
          <ResponsiveContainer width="100%" height={280}>
            <BarChart data={typeData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#E0E0E0" />
              <XAxis 
                dataKey="name" 
                tick={{ fontSize: 10, fontFamily: 'IBM Plex Mono' }} 
                tickLine={false}
              />
              <YAxis 
                tick={{ fontSize: 10, fontFamily: 'IBM Plex Mono' }} 
                tickLine={false}
                axisLine={{ stroke: '#1A1A1A' }}
              />
              <Tooltip 
                contentStyle={{ 
                  backgroundColor: '#F5F5F0', 
                  border: '2px solid #1A1A1A',
                  fontFamily: 'IBM Plex Mono',
                  fontSize: '12px'
                }}
              />
              <Bar dataKey="value" fill="#1A1A1A" />
            </BarChart>
          </ResponsiveContainer>
        </BrutalistCard>

        <BrutalistCard className="p-6">
          <Label className="block mb-6">OCR CONFIDENCE TREND</Label>
          <ResponsiveContainer width="100%" height={280}>
            <LineChart data={confidenceData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#E0E0E0" />
              <XAxis 
                dataKey="date" 
                tick={{ fontSize: 10, fontFamily: 'IBM Plex Mono' }} 
                tickLine={false}
              />
              <YAxis 
                domain={[0, 100]} 
                tick={{ fontSize: 10, fontFamily: 'IBM Plex Mono' }} 
                tickLine={false}
                axisLine={{ stroke: '#1A1A1A' }}
              />
              <Tooltip 
                contentStyle={{ 
                  backgroundColor: '#F5F5F0', 
                  border: '2px solid #1A1A1A',
                  fontFamily: 'IBM Plex Mono',
                  fontSize: '12px'
                }}
              />
              <Line 
                type="monotone" 
                dataKey="confidence" 
                stroke="#0066FF" 
                strokeWidth={2} 
                dot={{ fill: '#0066FF', strokeWidth: 0, r: 4 }}
                activeDot={{ r: 6, fill: '#1A1A1A' }}
              />
            </LineChart>
          </ResponsiveContainer>
        </BrutalistCard>

        <BrutalistCard className="p-6">
          <Label className="block mb-6">AUTHENTICITY CHECKS</Label>
          <ResponsiveContainer width="100%" height={280}>
            <BarChart data={authenticityData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#E0E0E0" />
              <XAxis 
                dataKey="name" 
                tick={{ fontSize: 10, fontFamily: 'IBM Plex Mono' }} 
                tickLine={false}
              />
              <YAxis 
                tick={{ fontSize: 10, fontFamily: 'IBM Plex Mono' }} 
                tickLine={false}
                axisLine={{ stroke: '#1A1A1A' }}
              />
              <Tooltip 
                contentStyle={{ 
                  backgroundColor: '#F5F5F0', 
                  border: '2px solid #1A1A1A',
                  fontFamily: 'IBM Plex Mono',
                  fontSize: '12px'
                }}
              />
              <Legend 
                wrapperStyle={{ fontFamily: 'IBM Plex Mono', fontSize: '11px' }}
              />
              <Bar dataKey="passed" fill="#1A1A1A" />
              <Bar dataKey="failed" fill="#FF3333" />
            </BarChart>
          </ResponsiveContainer>
        </BrutalistCard>
      </div>
    </div>
  );
}

function MetricCard({ 
  label, 
  value, 
  variant = 'default' 
}: { 
  label: string; 
  value: string; 
  variant?: 'default' | 'danger';
}) {
  return (
    <BrutalistCard className="p-6">
      <Label className="block mb-2">{label}</Label>
      <div className={cn(
        "text-display text-4xl tabular-nums",
        variant === 'danger' ? 'text-red-500' : 'text-near-black'
      )}>
        {value}
      </div>
    </BrutalistCard>
  );
}
