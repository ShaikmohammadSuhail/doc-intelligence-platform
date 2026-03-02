import { useState, useEffect } from 'react';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from '@/components/ui/dialog';
import { Separator } from '@/components/ui/separator';
import { Textarea } from '@/components/ui/textarea';
import { 
  AlertTriangle, 
  CheckCircle2, 
  XCircle, 
  RefreshCw,
  User,
  FileText,
  Eye,
  Image as ImageIcon,
  AlertCircle
} from 'lucide-react';

interface MismatchItem {
  doc_id: string;
  doc_type: string;
  user_id: string;
  uploaded_at: string;
  extracted_name: string;
  document_number: string;
  status: string;
  validation_flags: string[];
  image_url: string;
}

export function AdminMismatchReview() {
  const [mismatches, setMismatches] = useState<MismatchItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedItem, setSelectedItem] = useState<MismatchItem | null>(null);
  const [reviewNotes, setReviewNotes] = useState('');
  const [processing, setProcessing] = useState(false);
  const [stats, setStats] = useState({ total: 0, critical: 0, warning: 0 });

  const API_BASE = 'http://localhost:8000/v1';

  useEffect(() => {
    fetchMismatches();
  }, []);

  const fetchMismatches = async () => {
    try {
      setLoading(true);
      const response = await fetch(`${API_BASE}/admin/mismatches`);
      if (response.ok) {
        const data = await response.json();
        setMismatches(data.mismatches || []);
        setStats({
          total: data.count || 0,
          critical: data.mismatches?.filter((m: MismatchItem) => 
            m.validation_flags?.some(f => f.includes('MISMATCH') || f.includes('INVALID'))
          ).length || 0,
          warning: data.mismatches?.filter((m: MismatchItem) => 
            !m.validation_flags?.some(f => f.includes('MISMATCH') || f.includes('INVALID'))
          ).length || 0
        });
      }
    } catch (error) {
      console.error('Failed to fetch mismatches:', error);
    } finally {
      setLoading(false);
    }
  };

  const handleDecision = async (decision: 'approved' | 'rejected') => {
    if (!selectedItem) return;
    
    setProcessing(true);
    try {
      const response = await fetch(`${API_BASE}/profile/admin-review`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          doc_id: selectedItem.doc_id,
          decision: decision,
          admin_id: 'admin',
          notes: reviewNotes
        })
      });

      if (response.ok) {
        await fetchMismatches();
        setSelectedItem(null);
        setReviewNotes('');
      }
    } catch (error) {
      console.error('Review failed:', error);
    } finally {
      setProcessing(false);
    }
  };

  const getStatusBadge = (status: string) => {
    switch (status) {
      case 'mismatch':
        return <Badge className="bg-orange-100 text-orange-800"><AlertTriangle className="w-3 h-3 mr-1" />Mismatch</Badge>;
      case 'review':
        return <Badge className="bg-yellow-100 text-yellow-800"><AlertCircle className="w-3 h-3 mr-1" />Review</Badge>;
      case 'flagged':
        return <Badge className="bg-red-100 text-red-800"><XCircle className="w-3 h-3 mr-1" />Flagged</Badge>;
      default:
        return <Badge variant="secondary">{status}</Badge>;
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-screen">
        <RefreshCw className="w-8 h-8 animate-spin text-blue-600" />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-50 via-red-50 to-orange-50 p-6">
      <div className="max-w-7xl mx-auto space-y-6">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-3xl font-bold text-slate-800">Admin Mismatch Review</h1>
            <p className="text-slate-600 mt-1">Review and approve documents with validation issues</p>
          </div>
          <Button onClick={fetchMismatches} variant="outline">
            <RefreshCw className="w-4 h-4 mr-2" />
            Refresh
          </Button>
        </div>

        {/* Stats Cards */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <Card className="border-orange-200 bg-orange-50">
            <CardContent className="p-4">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm text-orange-600 font-medium">Pending Review</p>
                  <p className="text-3xl font-bold text-orange-800">{stats.total}</p>
                </div>
                <AlertTriangle className="w-10 h-10 text-orange-400" />
              </div>
            </CardContent>
          </Card>

          <Card className="border-red-200 bg-red-50">
            <CardContent className="p-4">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm text-red-600 font-medium">Critical Issues</p>
                  <p className="text-3xl font-bold text-red-800">{stats.critical}</p>
                </div>
                <XCircle className="w-10 h-10 text-red-400" />
              </div>
            </CardContent>
          </Card>

          <Card className="border-yellow-200 bg-yellow-50">
            <CardContent className="p-4">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm text-yellow-600 font-medium">Warnings</p>
                  <p className="text-3xl font-bold text-yellow-800">{stats.warning}</p>
                </div>
                <AlertCircle className="w-10 h-10 text-yellow-400" />
              </div>
            </CardContent>
          </Card>
        </div>

        {/* Alert Banner */}
        {stats.critical > 0 && (
          <Alert variant="destructive">
            <AlertTriangle className="h-5 w-5" />
            <AlertTitle>Critical Mismatches Detected</AlertTitle>
            <AlertDescription>
              There are {stats.critical} documents with critical name or identity mismatches requiring immediate review.
            </AlertDescription>
          </Alert>
        )}

        {/* Mismatch List */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <FileText className="w-5 h-5" />
              Documents Pending Review
            </CardTitle>
          </CardHeader>
          <CardContent>
            {mismatches.length === 0 ? (
              <div className="text-center py-12">
                <CheckCircle2 className="w-16 h-16 text-green-400 mx-auto mb-4" />
                <h3 className="text-lg font-medium text-slate-700">All Clear!</h3>
                <p className="text-slate-500">No documents pending mismatch review.</p>
              </div>
            ) : (
              <div className="space-y-4">
                {mismatches.map((item) => (
                  <div 
                    key={item.doc_id}
                    className="p-4 border rounded-lg hover:bg-slate-50 transition-colors cursor-pointer"
                    onClick={() => setSelectedItem(item)}
                  >
                    <div className="flex items-start justify-between">
                      <div className="flex items-start gap-4">
                        <div className="p-2 bg-orange-100 rounded-lg">
                          <FileText className="w-5 h-5 text-orange-600" />
                        </div>
                        <div>
                          <div className="flex items-center gap-2">
                            <h3 className="font-semibold text-slate-800">{item.doc_type}</h3>
                            {getStatusBadge(item.status)}
                          </div>
                          <p className="text-sm text-slate-500 mt-1">
                            ID: {item.doc_id} • User: {item.user_id}
                          </p>
                          <div className="mt-2 space-y-1">
                            <p className="text-sm">
                              <span className="text-slate-500">Extracted Name:</span>{' '}
                              <span className="font-medium text-slate-800">{item.extracted_name || 'N/A'}</span>
                            </p>
                            <p className="text-sm">
                              <span className="text-slate-500">Document Number:</span>{' '}
                              <span className="font-mono font-medium">{item.document_number || 'N/A'}</span>
                            </p>
                          </div>
                          {item.validation_flags?.length > 0 && (
                            <div className="flex flex-wrap gap-1 mt-2">
                              {item.validation_flags.map((flag, idx) => (
                                <Badge key={idx} variant="outline" className="text-xs border-red-200 text-red-700">
                                  {flag}
                                </Badge>
                              ))}
                            </div>
                          )}
                        </div>
                      </div>
                      <Button size="sm" variant="outline">
                        <Eye className="w-4 h-4 mr-1" />
                        Review
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        {/* Review Dialog */}
        <Dialog open={!!selectedItem} onOpenChange={() => setSelectedItem(null)}>
          <DialogContent className="max-w-2xl">
            <DialogHeader>
              <DialogTitle className="flex items-center gap-2">
                <AlertTriangle className="w-5 h-5 text-orange-500" />
                Document Review Required
              </DialogTitle>
              <DialogDescription>
                Review the document details and decide whether to approve or reject.
              </DialogDescription>
            </DialogHeader>

            {selectedItem && (
              <div className="space-y-4 mt-4">
                <div className="grid grid-cols-2 gap-4">
                  <Card>
                    <CardContent className="p-4">
                      <div className="flex items-center gap-2 text-slate-500 mb-2">
                        <FileText className="w-4 h-4" />
                        <span className="text-sm">Document Type</span>
                      </div>
                      <p className="font-semibold">{selectedItem.doc_type}</p>
                    </CardContent>
                  </Card>
                  <Card>
                    <CardContent className="p-4">
                      <div className="flex items-center gap-2 text-slate-500 mb-2">
                        <User className="w-4 h-4" />
                        <span className="text-sm">User ID</span>
                      </div>
                      <p className="font-semibold">{selectedItem.user_id}</p>
                    </CardContent>
                  </Card>
                </div>

                <Card className="border-orange-200">
                  <CardContent className="p-4">
                    <h4 className="font-medium text-orange-800 mb-2">Extracted Information</h4>
                    <div className="space-y-2">
                      <div className="flex justify-between">
                        <span className="text-slate-500">Name:</span>
                        <span className="font-medium">{selectedItem.extracted_name || 'N/A'}</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-500">Document Number:</span>
                        <span className="font-mono">{selectedItem.document_number || 'N/A'}</span>
                      </div>
                    </div>
                  </CardContent>
                </Card>

                {selectedItem.validation_flags?.length > 0 && (
                  <Alert variant="destructive">
                    <AlertTriangle className="h-4 w-4" />
                    <AlertTitle>Validation Issues</AlertTitle>
                    <AlertDescription>
                      <ul className="list-disc list-inside mt-2">
                        {selectedItem.validation_flags.map((flag, idx) => (
                          <li key={idx}>{flag}</li>
                        ))}
                      </ul>
                    </AlertDescription>
                  </Alert>
                )}

                <div className="p-4 bg-slate-50 rounded-lg">
                  <div className="flex items-center gap-2 mb-2">
                    <ImageIcon className="w-4 h-4 text-slate-500" />
                    <span className="text-sm text-slate-500">Document Image</span>
                  </div>
                  <Button 
                    variant="outline" 
                    className="w-full"
                    onClick={() => window.open(`${API_BASE}${selectedItem.image_url}`, '_blank')}
                  >
                    <Eye className="w-4 h-4 mr-2" />
                    View Original Document
                  </Button>
                </div>

                <div>
                  <label className="text-sm font-medium text-slate-700">Review Notes</label>
                  <Textarea
                    value={reviewNotes}
                    onChange={(e) => setReviewNotes(e.target.value)}
                    placeholder="Enter your review notes here..."
                    className="mt-1"
                  />
                </div>

                <DialogFooter className="gap-2">
                  <Button 
                    variant="outline" 
                    onClick={() => setSelectedItem(null)}
                  >
                    Cancel
                  </Button>
                  <Button 
                    variant="destructive"
                    onClick={() => handleDecision('rejected')}
                    disabled={processing}
                  >
                    <XCircle className="w-4 h-4 mr-2" />
                    Reject Document
                  </Button>
                  <Button 
                    className="bg-green-600 hover:bg-green-700"
                    onClick={() => handleDecision('approved')}
                    disabled={processing}
                  >
                    <CheckCircle2 className="w-4 h-4 mr-2" />
                    Approve Document
                  </Button>
                </DialogFooter>
              </div>
            )}
          </DialogContent>
        </Dialog>
      </div>
    </div>
  );
}
