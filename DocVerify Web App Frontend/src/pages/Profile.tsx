import { useState, useEffect } from 'react';
import { useStore } from '@/hooks/useStore';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '@/components/ui/dialog';
import { Separator } from '@/components/ui/separator';
import { 
  User, 
  CreditCard, 
  MapPin, 
  FileText, 
  CheckCircle2, 
  AlertTriangle, 
  XCircle,
  Upload,
  Shield,
  AlertCircle,
  ChevronRight,
  RefreshCw
} from 'lucide-react';

interface DocumentInfo {
  doc_id: string;
  type: string;
  type_label: string;
  number: string;
  status: 'verified' | 'pending' | 'rejected' | 'mismatch';
  uploaded_at: string;
  extracted_name: string;
  confidence: number;
}

interface ProfileData {
  profile_id: string;
  full_name: string;
  father_name: string;
  address: string;
  pincode: string;
  documents: DocumentInfo[];
  name_consistency: {
    is_consistent: boolean;
    variations: string[];
  };
  pincode_validation?: {
    valid: boolean;
    pincode: string;
    state?: string;
    district?: string;
    region_type?: 'urban' | 'rural' | 'unknown';
  };
}

interface MismatchAlert {
  doc_id: string;
  doc_type: string;
  field: string;
  expected_value: string;
  extracted_value: string;
  severity: 'warning' | 'error';
}

export function Profile() {
  const { isOnline } = useStore();
  const [profile, setProfile] = useState<ProfileData | null>(null);
  const [loading, setLoading] = useState(true);
  const [selectedDoc, setSelectedDoc] = useState<DocumentInfo | null>(null);
  const [mismatches, setMismatches] = useState<MismatchAlert[]>([]);
  const [showUploadDialog, setShowUploadDialog] = useState(false);
  const [uploading, setUploading] = useState(false);

  const API_BASE = 'http://localhost:8000/v1';

  useEffect(() => {
    fetchProfile();
  }, []);

  const fetchProfile = async () => {
    try {
      const response = await fetch(`${API_BASE}/profile`);
      if (response.ok) {
        const data = await response.json();
        setProfile(data);
        validateCrossDocument(data);
      }
    } catch (error) {
      console.error('Failed to fetch profile:', error);
    } finally {
      setLoading(false);
    }
  };

  const validateCrossDocument = (data: ProfileData) => {
    const alerts: MismatchAlert[] = [];
    const baseName = data.full_name?.toUpperCase().trim();
    
    data.documents?.forEach((doc: DocumentInfo) => {
      if (doc.extracted_name && baseName && 
          doc.extracted_name.toUpperCase().trim() !== baseName) {
        alerts.push({
          doc_id: doc.doc_id,
          doc_type: doc.type_label,
          field: 'Name',
          expected_value: baseName,
          extracted_value: doc.extracted_name,
          severity: 'error'
        });
      }
    });

    setMismatches(alerts);
  };

  const handleDocumentUpload = async (file: File, docType: string) => {
    setUploading(true);
    const formData = new FormData();
    formData.append('file', file);
    formData.append('operator_id', 'user');
    formData.append('expected_name', profile?.full_name || '');

    try {
      const response = await fetch(`${API_BASE}/verify`, {
        method: 'POST',
        body: formData
      });

      const result = await response.json();
      
      if (result.status === 'success' || result.status === 'pending') {
        // Check for name mismatch
        const extractedName = result.extracted_fields?.name?.value || 
                             result.extracted_fields?.aadhaar_number?.value;
        
        if (profile?.full_name && extractedName) {
          const nameMatch = compareNames(profile.full_name, extractedName);
          if (!nameMatch) {
            alert(`⚠️ NAME MISMATCH DETECTED!\n\nProfile Name: ${profile.full_name}\nDocument Name: ${extractedName}\n\nThis document will be flagged for admin review.`);
          }
        }
        
        await fetchProfile();
        setShowUploadDialog(false);
      }
    } catch (error) {
      console.error('Upload failed:', error);
    } finally {
      setUploading(false);
    }
  };

  const compareNames = (name1: string, name2: string): boolean => {
    const normalize = (n: string) => n.toUpperCase().replace(/[^A-Z]/g, '').trim();
    return normalize(name1) === normalize(name2);
  };

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'verified':
        return <CheckCircle2 className="w-4 h-4 text-green-500" />;
      case 'pending':
        return <RefreshCw className="w-4 h-4 text-yellow-500 animate-spin" />;
      case 'rejected':
        return <XCircle className="w-4 h-4 text-red-500" />;
      case 'mismatch':
        return <AlertTriangle className="w-4 h-4 text-orange-500" />;
      default:
        return <AlertCircle className="w-4 h-4 text-gray-400" />;
    }
  };

  const getStatusBadge = (status: string) => {
    const variants: Record<string, string> = {
      verified: 'bg-green-100 text-green-800 border-green-200',
      pending: 'bg-yellow-100 text-yellow-800 border-yellow-200',
      rejected: 'bg-red-100 text-red-800 border-red-200',
      mismatch: 'bg-orange-100 text-orange-800 border-orange-200'
    };
    return variants[status] || 'bg-gray-100 text-gray-800';
  };

  const documentTypes = [
    { id: 'pan', label: 'PAN Card', icon: CreditCard },
    { id: 'aadhaar', label: 'Aadhaar Card', icon: Shield },
    { id: 'passport', label: 'Passport', icon: FileText },
    { id: 'voter_id', label: 'Voter ID', icon: CreditCard },
    { id: 'ration_card', label: 'Ration Card', icon: FileText },
  ];

  if (loading) {
    return (
      <div className="flex items-center justify-center h-screen">
        <RefreshCw className="w-8 h-8 animate-spin text-blue-600" />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-50 via-blue-50 to-indigo-50 p-6">
      <div className="max-w-6xl mx-auto space-y-6">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-3xl font-bold text-slate-800">My Profile</h1>
            <p className="text-slate-600 mt-1">Manage your verified documents</p>
          </div>
          <div className="flex items-center gap-2">
            <div className={`w-3 h-3 rounded-full ${isOnline ? 'bg-green-500' : 'bg-red-500'}`} />
            <span className="text-sm text-slate-600">{isOnline ? 'Online' : 'Offline'}</span>
          </div>
        </div>

        {/* Mismatch Alerts */}
        {mismatches.length > 0 && (
          <Alert variant="destructive" className="border-red-400 bg-red-50">
            <AlertTriangle className="h-5 w-5" />
            <AlertTitle className="text-red-800 font-semibold">
              Document Verification Issues Detected
            </AlertTitle>
            <AlertDescription className="mt-2">
              <ul className="space-y-2 mt-2">
                {mismatches.map((mismatch, idx) => (
                  <li key={idx} className="text-sm">
                    <span className="font-medium">{mismatch.doc_type}:</span>{' '}
                    {mismatch.field} mismatch - Expected "{mismatch.expected_value}" 
                    but found "{mismatch.extracted_value}"
                  </li>
                ))}
              </ul>
            </AlertDescription>
          </Alert>
        )}

        {/* Profile Info Card */}
        <Card className="border-slate-200 shadow-lg">
          <CardHeader className="bg-gradient-to-r from-blue-600 to-indigo-600 text-white">
            <CardTitle className="flex items-center gap-2 text-xl">
              <User className="w-5 h-5" />
              Personal Information
            </CardTitle>
          </CardHeader>
          <CardContent className="p-6">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              <div className="space-y-4">
                <div>
                  <label className="text-sm font-medium text-slate-500 uppercase tracking-wide">
                    Full Name
                  </label>
                  <p className="text-lg font-semibold text-slate-800 mt-1">
                    {profile?.full_name || 'Not Available'}
                  </p>
                  {profile?.name_consistency?.is_consistent === false && (
                    <Badge variant="destructive" className="mt-1 text-xs">
                      Name Mismatch Across Documents
                    </Badge>
                  )}
                </div>
                
                <div>
                  <label className="text-sm font-medium text-slate-500 uppercase tracking-wide">
                    Father's Name
                  </label>
                  <p className="text-lg font-semibold text-slate-800 mt-1">
                    {profile?.father_name || 'Not Available'}
                  </p>
                </div>
              </div>

              <div className="space-y-4">
                <div>
                  <label className="text-sm font-medium text-slate-500 uppercase tracking-wide">
                    Address
                  </label>
                  <div className="flex items-start gap-2 mt-1">
                    <MapPin className="w-5 h-5 text-slate-400 mt-0.5" />
                    <p className="text-slate-800">
                      {profile?.address || 'Not Available'}
                    </p>
                  </div>
                </div>
                
                <div>
                  <label className="text-sm font-medium text-slate-500 uppercase tracking-wide">
                    PIN Code
                  </label>
                  <div className="flex items-center gap-3 mt-1">
                    <p className="text-lg font-semibold text-slate-800 font-mono">
                      {profile?.pincode || 'Not Available'}
                    </p>
                    {/* PIN Validation Badge */}
                    {profile?.pincode_validation && (
                      profile.pincode_validation.valid ? (
                        <Badge className="bg-green-100 text-green-800 text-xs">
                          <CheckCircle2 className="w-3 h-3 mr-1" />
                          Valid
                        </Badge>
                      ) : (
                        <Badge variant="destructive" className="text-xs">
                          <AlertTriangle className="w-3 h-3 mr-1" />
                          Invalid Format
                        </Badge>
                      )
                    )}
                  </div>
                  {/* PIN Region Info */}
                  {profile?.pincode_validation?.valid && profile?.pincode_validation?.state && (
                    <div className="mt-2 space-y-1 text-sm">
                      <p className="text-slate-600">
                        <span className="font-medium">Region:</span>{' '}
                        {profile.pincode_validation.state}
                      </p>
                      {profile.pincode_validation.region_type && (
                        <p className="text-slate-600">
                          <span className="font-medium">Type:</span>{' '}
                          {profile.pincode_validation.region_type === 'urban' ? '🏙️ Urban' : '🌾 Rural'}
                        </p>
                      )}
                    </div>
                  )}
                </div>
              </div>
            </div>

            <div className="mt-6 p-4 bg-blue-50 rounded-lg border border-blue-100">
              <div className="flex items-center gap-2 text-blue-800">
                <Shield className="w-5 h-5" />
                <span className="font-medium">Auto-Extracted from Documents</span>
              </div>
              <p className="text-sm text-blue-600 mt-1">
                This information is automatically extracted from your verified documents and cannot be edited.
              </p>
            </div>
          </CardContent>
        </Card>

        {/* Documents Section */}
        <div>
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-xl font-bold text-slate-800">Verified Documents</h2>
            <Button 
              onClick={() => setShowUploadDialog(true)}
              className="bg-blue-600 hover:bg-blue-700"
            >
              <Upload className="w-4 h-4 mr-2" />
              Add Document
            </Button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {profile?.documents?.map((doc) => (
              <Card 
                key={doc.doc_id} 
                className={`cursor-pointer transition-all hover:shadow-lg border-2 ${
                  doc.status === 'mismatch' ? 'border-orange-300' : 'border-transparent'
                }`}
                onClick={() => setSelectedDoc(doc)}
              >
                <CardContent className="p-4">
                  <div className="flex items-start justify-between">
                    <div className="flex items-center gap-3">
                      <div className="p-2 bg-blue-100 rounded-lg">
                        <CreditCard className="w-5 h-5 text-blue-600" />
                      </div>
                      <div>
                        <h3 className="font-semibold text-slate-800">{doc.type_label}</h3>
                        <p className="text-xs text-slate-500 font-mono mt-0.5">
                          {doc.number || 'Number N/A'}
                        </p>
                      </div>
                    </div>
                    <div className={getStatusBadge(doc.status)}>
                      {getStatusIcon(doc.status)}
                    </div>
                  </div>

                  <Separator className="my-3" />

                  <div className="space-y-2">
                    <div className="flex justify-between text-sm">
                      <span className="text-slate-500">Confidence</span>
                      <span className="font-medium">{(doc.confidence * 100).toFixed(0)}%</span>
                    </div>
                    <div className="flex justify-between text-sm">
                      <span className="text-slate-500">Extracted Name</span>
                      <span className="font-medium truncate max-w-[120px]">
                        {doc.extracted_name || 'N/A'}
                      </span>
                    </div>
                  </div>

                  {doc.status === 'mismatch' && (
                    <div className="mt-3 p-2 bg-orange-50 rounded border border-orange-200">
                      <div className="flex items-center gap-1 text-orange-700 text-xs">
                        <AlertTriangle className="w-3 h-3" />
                        <span>Name mismatch detected</span>
                      </div>
                    </div>
                  )}

                  <Button 
                    variant="ghost" 
                    size="sm" 
                    className="w-full mt-3 text-blue-600"
                    onClick={(e) => {
                      e.stopPropagation();
                      setSelectedDoc(doc);
                    }}
                  >
                    View Details
                    <ChevronRight className="w-4 h-4 ml-1" />
                  </Button>
                </CardContent>
              </Card>
            ))}

            {/* Add Document Placeholder */}
            <Card 
              className="border-dashed border-2 border-slate-300 cursor-pointer hover:border-blue-400 hover:bg-blue-50 transition-all"
              onClick={() => setShowUploadDialog(true)}
            >
              <CardContent className="p-4 flex flex-col items-center justify-center h-full min-h-[180px]">
                <div className="p-3 bg-slate-100 rounded-full mb-3">
                  <Upload className="w-6 h-6 text-slate-400" />
                </div>
                <p className="text-slate-600 font-medium">Add New Document</p>
                <p className="text-xs text-slate-400 mt-1 text-center">
                  Upload PAN, Aadhaar, Passport, etc.
                </p>
              </CardContent>
            </Card>
          </div>
        </div>

        {/* Document Detail Dialog */}
        <Dialog open={!!selectedDoc} onOpenChange={() => setSelectedDoc(null)}>
          <DialogContent className="max-w-lg">
            <DialogHeader>
              <DialogTitle className="flex items-center gap-2">
                {selectedDoc?.type_label}
                <Badge className={getStatusBadge(selectedDoc?.status || '')}>
                  {selectedDoc?.status?.toUpperCase()}
                </Badge>
              </DialogTitle>
              <DialogDescription>
                Document ID: {selectedDoc?.doc_id}
              </DialogDescription>
            </DialogHeader>

            <div className="space-y-4 mt-4">
              <div className="p-4 bg-slate-50 rounded-lg">
                <label className="text-sm font-medium text-slate-500">Document Number</label>
                <p className="text-xl font-mono font-semibold text-slate-800">
                  {selectedDoc?.number}
                </p>
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div className="p-3 bg-slate-50 rounded-lg">
                  <label className="text-xs font-medium text-slate-500">Extracted Name</label>
                  <p className="font-medium text-slate-800">{selectedDoc?.extracted_name}</p>
                </div>
                <div className="p-3 bg-slate-50 rounded-lg">
                  <label className="text-xs font-medium text-slate-500">Confidence Score</label>
                  <p className="font-medium text-slate-800">
                    {(selectedDoc?.confidence || 0) * 100}%
                  </p>
                </div>
              </div>

              {selectedDoc?.extracted_name && profile?.full_name && 
               selectedDoc.extracted_name.toUpperCase() !== profile.full_name.toUpperCase() && (
                <Alert variant="destructive">
                  <AlertTriangle className="h-4 w-4" />
                  <AlertTitle>Name Mismatch Alert</AlertTitle>
                  <AlertDescription>
                    This document shows name "{selectedDoc.extracted_name}" 
                    but profile name is "{profile.full_name}".
                    <br /><br />
                    <strong>Admin Action Required:</strong> This document is flagged 
                    for manual review before approval.
                  </AlertDescription>
                </Alert>
              )}

              <div className="flex gap-2">
                <Button 
                  variant="outline" 
                  className="flex-1"
                  onClick={() => window.open(`${API_BASE}/documents/${selectedDoc?.doc_id}/image`, '_blank')}
                >
                  View Original
                </Button>
                {selectedDoc?.status === 'mismatch' && (
                  <Button 
                    variant="destructive"
                    className="flex-1"
                  >
                    Reject Document
                  </Button>
                )}
              </div>
            </div>
          </DialogContent>
        </Dialog>

        {/* Upload Dialog */}
        <Dialog open={showUploadDialog} onOpenChange={setShowUploadDialog}>
          <DialogContent className="max-w-md">
            <DialogHeader>
              <DialogTitle>Upload New Document</DialogTitle>
              <DialogDescription>
                Select document type and upload your file
              </DialogDescription>
            </DialogHeader>

            <div className="space-y-4 mt-4">
              {documentTypes.map((docType) => {
                const isUploaded = profile?.documents?.some(
                  d => d.type === docType.id && d.status === 'verified'
                );
                
                return (
                  <div 
                    key={docType.id}
                    className={`p-3 rounded-lg border-2 transition-all ${
                      isUploaded 
                        ? 'border-green-200 bg-green-50' 
                        : 'border-slate-200 hover:border-blue-300 cursor-pointer'
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-3">
                        <docType.icon className={`w-5 h-5 ${isUploaded ? 'text-green-600' : 'text-slate-600'}`} />
                        <span className={`font-medium ${isUploaded ? 'text-green-800' : 'text-slate-800'}`}>
                          {docType.label}
                        </span>
                      </div>
                      {isUploaded ? (
                        <Badge className="bg-green-100 text-green-800">
                          <CheckCircle2 className="w-3 h-3 mr-1" />
                          Verified
                        </Badge>
                      ) : (
                        <label className="cursor-pointer">
                          <input 
                            type="file" 
                            className="hidden" 
                            accept=".jpg,.jpeg,.png,.pdf"
                            onChange={(e) => {
                              const file = e.target.files?.[0];
                              if (file) handleDocumentUpload(file, docType.id);
                            }}
                          />
                          <Button size="sm" variant="outline" disabled={uploading}>
                            {uploading ? <RefreshCw className="w-4 h-4 animate-spin" /> : 'Upload'}
                          </Button>
                        </label>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </DialogContent>
        </Dialog>
      </div>
    </div>
  );
}
