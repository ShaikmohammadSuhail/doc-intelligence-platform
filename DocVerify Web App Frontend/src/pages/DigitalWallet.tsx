import { useEffect, useState } from 'react';
import {
  Wallet, RefreshCw, Upload, Download, CheckCircle,
  User, Calendar, Hash, Building2, Shield, ChevronDown, ChevronUp,
  FileText, Globe, Landmark, Heart,
} from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { apiService } from '@/services/api';
import { BrutalistButton, BrutalistBadge, Label } from '@/components/Brutalist';
import { cn } from '@/lib/utils';

// ── Types ────────────────────────────────────────────────────────────────────

interface WalletDoc {
  doc_id: string;
  doc_type: string;
  filename: string;
  approved_at: string;
  name: string;
  document_number: string;
  date_of_birth: string;
  fields: Record<string, { value: string; confidence: number }>;
}

// ── Department config ─────────────────────────────────────────────────────────
// Mirrors the problem statement: "core verification layer across departments"

const DOC_META: Record<string, { label: string; dept: string; ministry: string; color: string }> = {
  'central::pan_v1':             { label: 'PAN Card',            dept: 'Income Tax Dept.',         ministry: 'Ministry of Finance',            color: '#1a237e' },
  'central::aadhaar_v1':         { label: 'Aadhaar Card',        dept: 'UIDAI',                    ministry: 'Ministry of Electronics & IT',   color: '#1a237e' },
  'central::passport_v1':        { label: 'Indian Passport',     dept: 'Passport Seva Kendra',     ministry: 'Ministry of External Affairs',   color: '#1a237e' },
  'central::voter_id_v1':        { label: 'Voter ID (EPIC)',      dept: 'Election Commission',      ministry: 'Constitutional Body',            color: '#1a237e' },
  'state::AP::ration_card_v1':   { label: 'Ration Card',         dept: 'Civil Supplies Dept.',     ministry: 'Govt. of Andhra Pradesh',        color: '#1b5e20' },
  'state::AP::caste_cert_v1':    { label: 'Caste Certificate',   dept: 'Revenue Department',       ministry: 'Govt. of Andhra Pradesh',        color: '#1b5e20' },
};

interface DeptConfig {
  id: string;
  label: string;
  shortLabel: string;
  authority: string;
  accentColor: string;
  bgColor: string;
  Icon: React.ElementType;
  templates: string[];
  serviceContext: string;   // problem-statement integration context
}

const DEPARTMENTS: DeptConfig[] = [
  {
    id: 'central',
    label: 'Central Government',
    shortLabel: 'CENTRAL GOVT',
    authority: 'Government of India',
    accentColor: '#1a237e',
    bgColor: '#e8eaf6',
    Icon: Landmark,
    templates: ['central::pan_v1', 'central::aadhaar_v1', 'central::passport_v1', 'central::voter_id_v1'],
    serviceContext: 'Income Tax, UIDAI, Passport Seva, Election Commission',
  },
  {
    id: 'state_ap',
    label: 'State Government — Andhra Pradesh',
    shortLabel: 'STATE AP',
    authority: 'Govt. of Andhra Pradesh',
    accentColor: '#1b5e20',
    bgColor: '#e8f5e9',
    Icon: Building2,
    templates: ['state::AP::ration_card_v1', 'state::AP::caste_cert_v1'],
    serviceContext: 'Civil Supplies, Revenue Dept., Welfare Schemes',
  },
  {
    id: 'financial',
    label: 'Financial Services',
    shortLabel: 'FINANCIAL',
    authority: 'RBI / SEBI / IRDAI',
    accentColor: '#e65100',
    bgColor: '#fbe9e7',
    Icon: Globe,
    templates: [],
    serviceContext: 'Bank KYC, Loan Docs, Insurance, SEBI DMAT',
  },
  {
    id: 'healthcare',
    label: 'Healthcare',
    shortLabel: 'HEALTHCARE',
    authority: 'Ministry of Health & Family Welfare',
    accentColor: '#880e4f',
    bgColor: '#fce4ec',
    Icon: Heart,
    templates: [],
    serviceContext: 'Ayushman Bharat, ABHA ID, Medical Records',
  },
];

// ── PAN Card visual preview ───────────────────────────────────────────────────

function DocCardPreview({ doc, color }: { doc: WalletDoc; color: string }) {
  const pan    = doc.document_number || '——————————';
  const name   = doc.name || '—';
  const dob    = doc.date_of_birth || '—';
  const father = doc.fields?.father_name?.value || '—';
  const meta   = DOC_META[doc.doc_type];

  return (
    <div
      className="relative w-full rounded-sm overflow-hidden select-none"
      style={{
        aspectRatio: '1.586',
        background: `linear-gradient(135deg, ${color}ee 0%, ${color}99 100%)`,
        boxShadow: '0 4px 16px rgba(0,0,0,0.25)',
      }}
    >
      {/* Subtle line texture */}
      <div className="absolute inset-0 opacity-10"
        style={{ backgroundImage: 'repeating-linear-gradient(0deg,transparent,transparent 3px,rgba(255,255,255,.06) 3px,rgba(255,255,255,.06) 4px)' }} />

      {/* Header */}
      <div className="absolute top-0 left-0 right-0 px-3 pt-1.5 pb-1 text-center"
           style={{ background: 'rgba(255,255,255,0.1)' }}>
        <p className="text-white/90 font-bold leading-none" style={{ fontSize: '5.5px', letterSpacing: '0.4px' }}>
          {meta?.ministry || 'GOVERNMENT OF INDIA'}
        </p>
        <p className="text-white/60" style={{ fontSize: '4.5px', letterSpacing: '0.8px' }}>
          {meta?.dept?.toUpperCase() || 'VERIFIED DOCUMENT'}
        </p>
      </div>

      {/* Body */}
      <div className="absolute inset-0 flex pt-7 px-3 pb-2 gap-2">
        {/* Photo zone */}
        <div className="flex flex-col items-center gap-1 shrink-0" style={{ width: '22%' }}>
          <div className="border border-white/30 bg-white/10 flex items-center justify-center rounded-sm w-full"
               style={{ aspectRatio: '0.75' }}>
            <User size={12} className="text-white/50" />
          </div>
          <div className="border border-white/20 bg-white/10 w-full rounded-sm"
               style={{ height: 8 }}>
            <p className="text-white/40 text-center" style={{ fontSize: '3px', paddingTop: 2 }}>SIGN</p>
          </div>
        </div>

        {/* Fields */}
        <div className="flex flex-col justify-between flex-1 pl-1">
          <div>
            <p className="text-white/60 uppercase" style={{ fontSize: '4px', letterSpacing: '0.8px' }}>
              {meta?.label || 'Document Number'}
            </p>
            <p className="text-yellow-300 font-bold tracking-widest" style={{ fontSize: '9px' }}>
              {pan}
            </p>
          </div>
          <div className="space-y-0.5">
            <MiniField label="Name" value={name} />
            {father !== '—' && <MiniField label="Father" value={father} />}
            <MiniField label="DOB" value={dob} />
          </div>
          <div className="flex justify-between items-end">
            <p className="text-white/40" style={{ fontSize: '3.5px' }}>Verified via DocVerify Platform</p>
            <div className="border border-green-400/60 rounded-full p-0.5">
              <CheckCircle size={9} className="text-green-400" />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function MiniField({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <p className="text-white/50 uppercase" style={{ fontSize: '3.5px', letterSpacing: '0.4px' }}>{label}</p>
      <p className="text-white/90 font-medium leading-tight" style={{ fontSize: '5.5px' }}>{value}</p>
    </div>
  );
}

// ── Single document card ──────────────────────────────────────────────────────

function DocumentCard({ doc, accentColor, onDownload }: { doc: WalletDoc; accentColor: string; onDownload: () => void }) {
  const meta = DOC_META[doc.doc_type];

  return (
    <div className="border-2 border-near-black bg-cream shadow-[3px_3px_0px_0px_#1A1A1A] flex flex-col">
      {/* Colored top stripe */}
      <div className="h-1 w-full" style={{ background: accentColor }} />

      <div className="p-4 flex flex-col gap-3 flex-1">
        {/* Header row */}
        <div className="flex items-start justify-between">
          <div>
            <p className="font-display font-bold text-xs uppercase tracking-tight">{meta?.label || doc.doc_type}</p>
            <p className="font-mono text-[9px] text-medium-gray">{meta?.dept}</p>
          </div>
          <BrutalistBadge variant="accent" className="text-[8px] px-2 py-0.5">
            <CheckCircle size={8} className="inline mr-1" />
            VERIFIED
          </BrutalistBadge>
        </div>

        {/* Visual card preview */}
        <DocCardPreview doc={doc} color={accentColor} />

        {/* Key fields */}
        <div className="grid grid-cols-2 gap-x-3 gap-y-1.5 text-xs">
          {doc.name && (
            <div className="flex items-start gap-1">
              <User size={10} className="text-medium-gray mt-0.5 shrink-0" />
              <div className="min-w-0">
                <Label className="text-[8px] block">Name</Label>
                <p className="font-mono text-[11px] truncate">{doc.name}</p>
              </div>
            </div>
          )}
          {doc.document_number && (
            <div className="flex items-start gap-1">
              <Hash size={10} className="text-medium-gray mt-0.5 shrink-0" />
              <div className="min-w-0">
                <Label className="text-[8px] block">
                  {doc.doc_type === 'central::pan_v1' ? 'PAN' :
                   doc.doc_type === 'central::aadhaar_v1' ? 'Aadhaar No.' : 'ID No.'}
                </Label>
                <p className="font-mono text-[11px] tracking-wider truncate">{doc.document_number}</p>
              </div>
            </div>
          )}
          {doc.date_of_birth && (
            <div className="flex items-start gap-1">
              <Calendar size={10} className="text-medium-gray mt-0.5 shrink-0" />
              <div>
                <Label className="text-[8px] block">DOB</Label>
                <p className="font-mono text-[11px]">{doc.date_of_birth}</p>
              </div>
            </div>
          )}
          <div className="flex items-start gap-1">
            <Shield size={10} className="text-medium-gray mt-0.5 shrink-0" />
            <div>
              <Label className="text-[8px] block">Approved</Label>
              <p className="font-mono text-[11px]">
                {doc.approved_at
                  ? new Date(doc.approved_at).toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: '2-digit' })
                  : '—'}
              </p>
            </div>
          </div>
        </div>

        {/* Download */}
        <button
          onClick={onDownload}
          className="mt-auto flex items-center justify-center gap-2 w-full border-2 border-near-black py-2 font-mono text-[10px] uppercase tracking-wider hover:bg-near-black hover:text-cream transition-colors"
        >
          <Download size={12} />
          Download Original
        </button>
      </div>
    </div>
  );
}

// ── Department section ────────────────────────────────────────────────────────

function DepartmentSection({
  dept,
  docs,
  onDownload,
}: {
  dept: DeptConfig;
  docs: WalletDoc[];
  onDownload: (doc: WalletDoc) => void;
}) {
  const [expanded, setExpanded] = useState(true);
  const Icon = dept.Icon;
  const hasDoc = docs.length > 0;

  return (
    <div className="border-2 border-near-black overflow-hidden">
      {/* Department header */}
      <button
        className="w-full flex items-center justify-between px-5 py-4 text-left transition-colors hover:opacity-90"
        style={{ background: hasDoc ? dept.accentColor : '#9e9e9e' }}
        onClick={() => setExpanded(v => !v)}
      >
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 border-2 border-white/30 flex items-center justify-center rounded-sm">
            <Icon size={16} className="text-white" />
          </div>
          <div className="text-left">
            <p className="font-display font-bold text-sm uppercase tracking-tight text-white leading-tight">
              {dept.label}
            </p>
            <p className="font-mono text-[10px] text-white/70 uppercase">{dept.authority}</p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          {/* Doc count badge */}
          <div className={cn(
            'px-3 py-1 border-2 font-mono text-xs font-bold',
            hasDoc ? 'border-white/50 text-white bg-white/10' : 'border-white/20 text-white/50 bg-white/5'
          )}>
            {docs.length} DOC{docs.length !== 1 ? 'S' : ''}
          </div>
          {expanded ? <ChevronUp size={16} className="text-white/80" /> : <ChevronDown size={16} className="text-white/80" />}
        </div>
      </button>

      {/* Service context strip */}
      <div className="px-5 py-2 border-b border-near-black" style={{ background: dept.bgColor }}>
        <p className="font-mono text-[10px] text-medium-gray uppercase tracking-wider">
          <span className="font-bold text-near-black">Services: </span>{dept.serviceContext}
        </p>
      </div>

      {/* Body */}
      {expanded && (
        <div className="p-5 bg-cream">
          {hasDoc ? (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
              {docs.map(doc => (
                <DocumentCard
                  key={doc.doc_id}
                  doc={doc}
                  accentColor={dept.accentColor}
                  onDownload={() => onDownload(doc)}
                />
              ))}
            </div>
          ) : (
            /* Empty integration slot */
            <div className="border-2 border-dashed border-medium-gray p-8 text-center space-y-2">
              <FileText size={28} strokeWidth={1} className="mx-auto text-medium-gray" />
              <p className="font-mono text-xs text-medium-gray uppercase tracking-wider">
                No verified documents in this department
              </p>
              <p className="font-mono text-[10px] text-medium-gray">
                Upload a document from this department to enable integration
              </p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

// ── Main page ─────────────────────────────────────────────────────────────────

export function DigitalWallet() {
  const navigate              = useNavigate();
  const [docs, setDocs]       = useState<WalletDoc[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError]     = useState('');

  const load = async () => {
    setLoading(true);
    setError('');
    try {
      setDocs(await apiService.getWallet());
    } catch (e: any) {
      setError(e?.message || 'Failed to load wallet');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  const handleDownload = (doc: WalletDoc) => {
    const a   = Object.assign(document.createElement('a'), {
      href:     `${apiService.getBaseUrl()}/v1/documents/${doc.doc_id}/image`,
      download: doc.filename || `${doc.doc_id}.jpg`,
    });
    a.click();
  };

  // Group docs by department
  const deptDocs = (dept: DeptConfig) =>
    docs.filter(d => dept.templates.includes(d.doc_type));

  const activeDepts = DEPARTMENTS.filter(d => deptDocs(d).length > 0).length;
  const totalDepts  = DEPARTMENTS.length;

  return (
    <div className="space-y-6">

      {/* ── Page Header ── */}
      <div className="flex items-start justify-between">
        <div className="flex items-center gap-4">
          <Wallet size={32} strokeWidth={1.5} />
          <div>
            <h2 className="font-display text-2xl font-bold uppercase tracking-tight">Digital Wallet</h2>
            <p className="font-mono text-xs text-medium-gray uppercase mt-1">
              Department-wise verified document store
            </p>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <BrutalistButton variant="accent" onClick={() => navigate('/')}>
            <Upload size={13} className="mr-2" />
            UPLOAD NEW
          </BrutalistButton>
          <BrutalistButton variant="outline" onClick={load}>
            <RefreshCw size={13} className="mr-2" />
            REFRESH
          </BrutalistButton>
        </div>
      </div>

      {/* ── Platform summary bar ── */}
      <div className="border-2 border-near-black bg-near-black text-cream px-5 py-4">
        <p className="font-mono text-[10px] uppercase text-medium-gray tracking-widest mb-3">
          Platform Coverage — Core Verification Layer
        </p>
        <div className="grid grid-cols-4 gap-4">
          <SummaryStat label="Total Documents" value={String(docs.length)} />
          <SummaryStat label="Departments" value={`${activeDepts} / ${totalDepts}`} />
          <SummaryStat
            label="Central Govt"
            value={String(deptDocs(DEPARTMENTS[0]).length)}
            sub="docs verified"
          />
          <SummaryStat
            label="State (AP)"
            value={String(deptDocs(DEPARTMENTS[1]).length)}
            sub="docs verified"
          />
        </div>
      </div>

      {/* ── Integration mode indicator ── */}
      <div className="flex items-center gap-3 border-2 border-accent bg-blue-50 px-4 py-2.5">
        <Shield size={14} className="text-accent shrink-0" />
        <p className="font-mono text-[10px] uppercase text-accent tracking-wide">
          Online mode — documents sync across departments in real time. Offline submissions will sync automatically when connection is restored.
        </p>
      </div>

      {/* ── Loading / Error ── */}
      {loading && (
        <div className="border-2 border-near-black p-12 text-center">
          <p className="font-mono text-sm text-medium-gray uppercase animate-pulse">Loading wallet…</p>
        </div>
      )}
      {!loading && error && (
        <div className="border-2 border-red-500 p-6 text-center">
          <p className="font-mono text-sm text-red-500 uppercase">{error}</p>
        </div>
      )}

      {/* ── Department sections ── */}
      {!loading && !error && (
        <div className="space-y-4">
          {DEPARTMENTS.map(dept => (
            <DepartmentSection
              key={dept.id}
              dept={dept}
              docs={deptDocs(dept)}
              onDownload={handleDownload}
            />
          ))}
        </div>
      )}

      {/* ── Empty full-wallet CTA ── */}
      {!loading && !error && docs.length === 0 && (
        <div className="border-2 border-dashed border-near-black p-12 text-center space-y-4">
          <Wallet size={40} strokeWidth={1} className="mx-auto text-medium-gray" />
          <p className="font-mono text-sm text-medium-gray uppercase tracking-wider">
            No verified documents in any department yet
          </p>
          <BrutalistButton variant="accent" onClick={() => navigate('/')}>
            <Upload size={13} className="mr-2" />
            Upload Your First Document
          </BrutalistButton>
        </div>
      )}
    </div>
  );
}

function SummaryStat({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="border-l border-medium-gray pl-4 first:border-l-0 first:pl-0">
      <p className="font-mono text-[9px] uppercase text-medium-gray tracking-wider">{label}</p>
      <p className="font-display text-2xl font-bold text-cream">{value}</p>
      {sub && <p className="font-mono text-[9px] text-medium-gray">{sub}</p>}
    </div>
  );
}
