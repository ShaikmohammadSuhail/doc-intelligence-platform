import { useMemo, useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { Search, RefreshCw, Eye, CheckCircle, X, XCircle, Clock, User, Calendar, Hash, Shield, AlertTriangle } from 'lucide-react';
import { useStore } from '@/hooks/useStore';
import { apiService } from '@/services/api';
import { cn } from '@/lib/utils';
import { BrutalistCard, BrutalistBadge, BrutalistButton, Label } from '@/components/Brutalist';

const filters = [
  { value: 'all',          label: 'ALL' },
  { value: 'pending',      label: 'PENDING' },
  { value: 'auto_approved',label: 'AUTO-APPROVED' },
  { value: 'review',       label: 'REVIEW' },
  { value: 'flagged',      label: 'FLAGGED' },
  { value: 'corrected',    label: 'CORRECTED' },
];

const FIELD_ICONS: Record<string, React.ElementType> = {
  name:            User,
  full_name:       User,
  father_name:     User,
  dob:             Calendar,
  date_of_birth:   Calendar,
  pan_number:      Hash,
  document_number: Hash,
  aadhaar_number:  Shield,
};

// ── Approval Modal ────────────────────────────────────────────────────────────
function ApprovalModal({
  docId,
  onClose,
  onDecision,
}: {
  docId: string;
  onClose: () => void;
  onDecision: (decision: 'approved' | 'rejected') => void;
}) {
  const [doc, setDoc]           = useState<any>(null);
  const [loading, setLoading]   = useState(true);
  const [deciding, setDeciding] = useState(false);
  const [error, setError]       = useState('');

  useEffect(() => {
    (async () => {
      try {
        const data = await apiService.getDocument(docId);
        setDoc(data);
      } catch (e: any) {
        setError(e?.message || 'Failed to load document');
      } finally {
        setLoading(false);
      }
    })();
  }, [docId]);

  const handleDecision = async (decision: 'approved' | 'rejected') => {
    setDeciding(true);
    try {
      await apiService.submitCorrection(docId, decision);
      onDecision(decision);
    } catch {
      setError('Failed to submit decision');
    } finally {
      setDeciding(false);
    }
  };

  const fields = doc?.fields || {};
  const validation = doc?.validation || {};
  const tamper = doc?.tamper || {};
  const detection = doc?.detection || {};

  return (
    /* Backdrop */
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      style={{ background: 'rgba(0,0,0,0.7)' }}
      onClick={(e) => e.target === e.currentTarget && onClose()}
    >
      <div className="w-full max-w-2xl max-h-[90vh] overflow-y-auto bg-cream border-2 border-near-black shadow-[8px_8px_0px_0px_#1A1A1A]">

        {/* Modal header */}
        <div className="flex items-center justify-between px-6 py-4 border-b-2 border-near-black bg-near-black text-cream">
          <div>
            <p className="font-mono text-xs uppercase tracking-widest text-medium-gray">Admin Review</p>
            <h2 className="font-display font-bold text-lg uppercase">Document Approval</h2>
          </div>
          <button onClick={onClose} className="p-1 hover:text-accent transition-colors">
            <X size={20} />
          </button>
        </div>

        {loading && (
          <div className="p-12 text-center">
            <p className="font-mono text-sm text-medium-gray uppercase animate-pulse">Loading document…</p>
          </div>
        )}

        {!loading && error && (
          <div className="p-8 text-center">
            <p className="font-mono text-sm text-red-500 uppercase">{error}</p>
          </div>
        )}

        {!loading && !error && doc && (
          <div className="p-6 space-y-6">

            {/* Doc ID + type */}
            <div className="flex items-center justify-between">
              <div>
                <Label className="block">Document ID</Label>
                <p className="font-mono text-xs mt-0.5">{docId}</p>
              </div>
              <BrutalistBadge variant="outline">
                {doc.document_type?.replace('central::', '').replace('_v1', '').toUpperCase() || 'UNKNOWN'}
              </BrutalistBadge>
            </div>

            {/* OCR confidence */}
            <div className="grid grid-cols-3 gap-4">
              <ModalStat label="OCR Confidence" value={`${doc.ocr_confidence ?? 0}%`}
                color={doc.ocr_confidence > 70 ? 'green' : 'red'} />
              <ModalStat label="Tamper" value={tamper.is_suspicious ? 'SUSPICIOUS' : 'CLEAN'}
                color={tamper.is_suspicious ? 'red' : 'green'} />
              <ModalStat label="Stamp" value={detection.stamp_detected ? 'FOUND' : 'NONE'}
                color={detection.stamp_detected ? 'green' : 'neutral'} />
            </div>

            {/* Extracted fields */}
            <div>
              <Label className="block mb-3">Extracted Fields</Label>
              {Object.keys(fields).length === 0 ? (
                <p className="font-mono text-xs text-medium-gray">No fields extracted</p>
              ) : (
                <div className="space-y-2">
                  {Object.entries(fields).map(([key, data]: [string, any]) => {
                    const Icon = FIELD_ICONS[key] || Hash;
                    const conf = Number(data?.confidence ?? 0);
                    return (
                      <div key={key} className="flex items-center gap-3 border border-light-gray p-3">
                        <Icon size={14} className="text-medium-gray shrink-0" />
                        <div className="flex-1 min-w-0">
                          <Label className="block text-[9px]">{key.replace(/_/g, ' ').toUpperCase()}</Label>
                          <p className="font-mono text-sm font-medium truncate">{data?.value || '—'}</p>
                        </div>
                        <div className="text-right shrink-0">
                          <span className={cn(
                            'font-mono text-[10px] px-1.5 py-0.5 border',
                            conf >= 80 ? 'border-green-500 text-green-600 bg-green-50' :
                            conf >= 50 ? 'border-yellow-500 text-yellow-600 bg-yellow-50' :
                                         'border-red-400 text-red-500 bg-red-50'
                          )}>
                            {conf}%
                          </span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            {/* Validation flags */}
            {validation.errors?.length > 0 && (
              <div>
                <Label className="block mb-2">Validation Issues</Label>
                <div className="space-y-1">
                  {validation.errors.map((flag: string, i: number) => (
                    <div key={i} className="flex items-center gap-2 border border-yellow-400 bg-yellow-50 px-3 py-2">
                      <AlertTriangle size={12} className="text-yellow-600 shrink-0" />
                      <p className="font-mono text-xs">{flag}</p>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Tamper flags */}
            {tamper.flags?.length > 0 && (
              <div>
                <Label className="block mb-2">Tamper Flags</Label>
                <div className="space-y-1">
                  {tamper.flags.map((flag: string, i: number) => (
                    <div key={i} className="flex items-center gap-2 border border-red-400 bg-red-50 px-3 py-2">
                      <Shield size={12} className="text-red-600 shrink-0" />
                      <p className="font-mono text-xs">{flag}</p>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Decision buttons */}
            <div className="flex gap-3 pt-2 border-t-2 border-near-black">
              <BrutalistButton
                variant="accent"
                className="flex-1 flex items-center justify-center gap-2"
                disabled={deciding}
                onClick={() => handleDecision('approved')}
              >
                <CheckCircle size={14} />
                {deciding ? 'SAVING…' : 'APPROVE'}
              </BrutalistButton>
              <BrutalistButton
                variant="solid"
                className="flex-1 flex items-center justify-center gap-2 !bg-red-600 !border-red-600"
                disabled={deciding}
                onClick={() => handleDecision('rejected')}
              >
                <XCircle size={14} />
                REJECT
              </BrutalistButton>
              <BrutalistButton variant="outline" onClick={onClose} disabled={deciding}>
                CANCEL
              </BrutalistButton>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function ModalStat({ label, value, color }: { label: string; value: string; color: 'green' | 'red' | 'neutral' }) {
  const colors = { green: 'text-green-600 bg-green-50 border-green-300', red: 'text-red-600 bg-red-50 border-red-300', neutral: 'text-dark-gray bg-off-white border-light-gray' };
  return (
    <div className={cn('border px-3 py-2 text-center', colors[color])}>
      <Label className="block text-[9px]">{label}</Label>
      <p className="font-mono text-xs font-bold mt-0.5">{value}</p>
    </div>
  );
}

// ── Queue Page ────────────────────────────────────────────────────────────────
export function Queue() {
  const navigate = useNavigate();
  const { queue, fetchQueue, isOnline, addNotification } = useStore();
  const [activeFilter,  setActiveFilter]  = useState('all');
  const [searchQuery,   setSearchQuery]   = useState('');
  const [isRefreshing,  setIsRefreshing]  = useState(false);
  const [reviewDocId,   setReviewDocId]   = useState<string | null>(null);

  const handleRefresh = async () => {
    setIsRefreshing(true);
    await fetchQueue();
    setIsRefreshing(false);
  };

  const handleDecision = async (decision: 'approved' | 'rejected') => {
    setReviewDocId(null);
    addNotification({ type: 'success', message: `Document ${decision}` });
    if (decision === 'approved') navigate('/digital-wallet');
    else await fetchQueue();
  };

  const filteredQueue = useMemo(() => {
    let result = queue || [];
    if (activeFilter !== 'all') result = result.filter((item) => item.status === activeFilter);
    if (searchQuery) {
      const q = searchQuery.toLowerCase();
      result = result.filter((item) =>
        item.doc_id?.toLowerCase().includes(q) ||
        item.document_type?.toLowerCase().includes(q)
      );
    }
    return [...result].sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime());
  }, [queue, activeFilter, searchQuery]);

  const safeQueue = queue || [];

  return (
    <div className="space-y-8">
      {/* Approval modal */}
      {reviewDocId && (
        <ApprovalModal
          docId={reviewDocId}
          onClose={() => setReviewDocId(null)}
          onDecision={handleDecision}
        />
      )}

      {/* Header */}
      <div className="flex items-end justify-between">
        <div>
          <Label>DOCUMENT QUEUE</Label>
          <h1 className="text-display text-5xl mt-2">QUEUE</h1>
        </div>
        <BrutalistButton variant="outline" onClick={handleRefresh} disabled={!isOnline || isRefreshing}>
          <RefreshCw className={cn('w-4 h-4 mr-2', isRefreshing && 'animate-spin')} />
          REFRESH
        </BrutalistButton>
      </div>

      {/* Pending alert banner */}
      {safeQueue.filter(d => d.status === 'pending').length > 0 && (
        <div className="flex items-center gap-3 border-2 border-yellow-500 bg-yellow-50 px-4 py-3">
          <Clock size={16} className="text-yellow-600 shrink-0" />
          <p className="font-mono text-xs uppercase tracking-wider text-yellow-700">
            <strong>{safeQueue.filter(d => d.status === 'pending').length}</strong> document(s) awaiting admin approval — click REVIEW to inspect and approve
          </p>
        </div>
      )}

      {/* Filters */}
      <div className="flex flex-wrap gap-2">
        {filters.map((filter) => (
          <button
            key={filter.value}
            onClick={() => setActiveFilter(filter.value)}
            className={cn(
              'px-4 py-2 border-2 border-near-black font-mono text-xs uppercase tracking-wider transition-all duration-150',
              activeFilter === filter.value ? 'bg-near-black text-cream' : 'bg-cream hover:bg-off-white'
            )}
          >
            {filter.label}
          </button>
        ))}
      </div>

      {/* Search */}
      <div className="relative">
        <Search className="w-5 h-5 absolute left-4 top-1/2 -translate-y-1/2 text-dark-gray" />
        <input
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          placeholder="SEARCH BY DOCUMENT ID OR TYPE"
          className="w-full bg-cream border-2 border-near-black px-4 py-3 pl-12 font-mono text-sm uppercase tracking-wider shadow-[4px_4px_0px_0px_#E0E0E0] focus:outline-none"
        />
      </div>

      {/* Table */}
      <BrutalistCard className="p-0 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead>
              <tr className="bg-near-black text-cream border-b-2 border-near-black">
                {['DOC ID', 'TYPE', 'STATUS', 'OCR CONF', 'QR', 'STAMP', 'DATE', 'ACTIONS'].map((h) => (
                  <th key={h} className="px-4 py-4 text-left font-mono text-[11px] uppercase tracking-wider">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {filteredQueue.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-4 py-16 text-center">
                    <div className="font-mono text-dark-gray uppercase tracking-wider">No documents found</div>
                  </td>
                </tr>
              ) : (
                filteredQueue.map((item, index) => (
                  <tr
                    key={item.doc_id}
                    className={cn(
                      'border-b border-light-gray hover:bg-off-white transition-colors',
                      index === filteredQueue.length - 1 && 'border-b-0',
                      item.status === 'pending' && 'bg-yellow-50/50'
                    )}
                  >
                    <td className="px-4 py-4 font-mono text-xs">{shorten(item.doc_id)}</td>
                    <td className="px-4 py-4 font-mono text-xs uppercase">
                      {item.document_type?.replace('central::', '').replace('_v1', '') || '—'}
                    </td>
                    <td className="px-4 py-4"><StatusBadge status={item.status} /></td>
                    <td className="px-4 py-4 font-mono text-xs">{Math.round(item.ocr_confidence)}%</td>
                    <td className="px-4 py-4 font-mono text-xs">{item.qr_authentic ? 'YES' : '—'}</td>
                    <td className="px-4 py-4 font-mono text-xs">{item.stamp_detected ? 'YES' : 'NO'}</td>
                    <td className="px-4 py-4 font-mono text-xs">{formatDate(item.created_at)}</td>
                    <td className="px-4 py-4">
                      <button
                        className={cn(
                          'flex items-center gap-1 font-mono text-xs uppercase tracking-wider transition-colors px-2 py-1 border',
                          item.status === 'pending'
                            ? 'border-yellow-500 text-yellow-700 bg-yellow-50 hover:bg-yellow-100'
                            : 'border-transparent text-dark-gray hover:text-accent'
                        )}
                        onClick={() => setReviewDocId(item.doc_id)}
                      >
                        <Eye className="w-4 h-4" />
                        {item.status === 'pending' ? 'REVIEW' : 'VIEW'}
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </BrutalistCard>

      {/* Footer */}
      <div className="flex items-center justify-between">
        <p className="font-mono text-xs text-dark-gray uppercase tracking-wider">
          Showing {filteredQueue.length} of {safeQueue.length} documents
        </p>
        {isOnline && <BrutalistBadge variant="outline">AUTO-REFRESH ENABLED</BrutalistBadge>}
      </div>
    </div>
  );
}

function StatusBadge({ status }: { status: string }) {
  const variants: Record<string, 'solid' | 'accent' | 'outline'> = {
    auto_approved: 'solid', approved: 'solid',
    flagged: 'accent',      rejected: 'accent',
    pending: 'outline',     review: 'outline', corrected: 'outline',
  };
  return (
    <BrutalistBadge variant={variants[status] || 'outline'}>
      {status.replace(/_/g, ' ')}
    </BrutalistBadge>
  );
}

function shorten(id: string) {
  if (!id) return '—';
  return id.length > 16 ? `${id.slice(0, 6)}...${id.slice(-6)}` : id;
}

function formatDate(dateString: string) {
  if (!dateString) return '—';
  return new Date(dateString).toLocaleDateString('en-US', {
    month: '2-digit', day: '2-digit', year: '2-digit',
    hour: '2-digit', minute: '2-digit',
  });
}
