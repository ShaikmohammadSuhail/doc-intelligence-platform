import React, { useEffect, useRef, useState } from 'react';
import { useSearchParams, useNavigate } from 'react-router-dom';
import {
  Upload, Loader2, CheckCircle, AlertTriangle, FileText, CheckCircle2, X,
  User, Calendar, Hash, CreditCard, FileDigit, MapPin, Briefcase, Shield, Info,
  Languages, Globe2
} from 'lucide-react';
import { useStore } from '@/hooks/useStore';
import { apiService } from '@/services/api';
import { BrutalistCard, BrutalistButton, BrutalistBadge, Label, StatCard } from '@/components/Brutalist';
import { cn } from '@/lib/utils';

const processingSteps = ['UPLOADING', 'OCR PROCESSING', 'CLASSIFYING', 'EXTRACTING', 'VALIDATING', 'DONE'];

const prettyFieldName = (name: string) => name.replace(/_/g, ' ').toUpperCase();

const confidenceLabel = (value: number) => {
  const n = Number(value || 0);
  if (!Number.isFinite(n) || n <= 0) return 'N/A';
  return `${Math.round(n)}%`;
};

// Field icons for better visual recognition
const fieldIcons: Record<string, React.ElementType> = {
  name: User,
  full_name: User,
  father_name: User,
  mother_name: User,
  parent_name: User,
  dob: Calendar,
  date_of_birth: Calendar,
  pan_number: CreditCard,
  document_number: FileDigit,
  id_number: FileDigit,
  aadhaar_number: Shield,
  address: MapPin,
  occupation: Briefcase,
  gender: User,
  nationality: MapPin,
  issue_date: Calendar,
  expiry_date: Calendar,
};

// Field categories for grouping
const fieldCategories: Record<string, string[]> = {
  'PERSONAL': ['name', 'full_name', 'father_name', 'mother_name', 'parent_name', 'gender', 'nationality'],
  'DOCUMENT': ['pan_number', 'document_number', 'id_number', 'aadhaar_number'],
  'DATES': ['dob', 'date_of_birth', 'issue_date', 'expiry_date'],
  'LOCATION': ['address'],
  'OTHER': ['occupation']
};

export function Dashboard() {
  const { settings, stats, addNotification, currentVerification, setCurrentVerification } = useStore();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [operatorId, setOperatorId] = useState(settings.defaultOperatorId);
  const [isProcessing, setIsProcessing] = useState(false);
  const [currentStep, setCurrentStep] = useState(0);
  const [isDragging, setIsDragging] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // ── Language / Translation state ─────────────────────────────────────────
  const [showTranslated, setShowTranslated] = useState(false);
  const [translatedFields, setTranslatedFields] = useState<Record<string, string>>({});
  const [detectedLanguage, setDetectedLanguage] = useState('English');
  const [isTranslating, setIsTranslating] = useState(false);

  const multilingual = (currentVerification as any)?.multilingual;
  const isMultilingual = multilingual?.is_multilingual || multilingual?.language !== 'English';

  const handleToggleLanguage = async () => {
    if (!currentVerification) return;
    if (!showTranslated && Object.keys(translatedFields).length === 0) {
      setIsTranslating(true);
      try {
        const result = await apiService.translateDocument(currentVerification.doc_id);
        setTranslatedFields(result.translated_fields || {});
        setDetectedLanguage(result.detected_language || 'English');
        setShowTranslated(true);
      } catch {
        addNotification({ type: 'error', message: 'Translation failed' });
      } finally {
        setIsTranslating(false);
      }
    } else {
      setShowTranslated(v => !v);
    }
  };

  // Get effective field value (original or translated)
  const getFieldValue = (key: string, originalValue: string) => {
    if (showTranslated && translatedFields[key]) return translatedFields[key];
    return originalValue;
  };

  useEffect(() => {
    const docId = searchParams.get('docId');
    if (!docId) return;
    apiService.getDocument(docId)
      .then(setCurrentVerification)
      .catch(() => addNotification({ type: 'error', message: 'Failed to load document' }));
  }, [searchParams, setCurrentVerification, addNotification]);

  const validateAndSetFile = (file: File) => {
    const validTypes = ['image/jpeg', 'image/png', 'application/pdf'];
    if (!validTypes.includes(file.type)) {
      addNotification({ type: 'error', message: 'Invalid file type. Use JPG, PNG, or PDF.' });
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      addNotification({ type: 'error', message: 'File too large. Max 10MB.' });
      return;
    }
    setSelectedFile(file);
  };

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    const file = e.dataTransfer.files[0];
    if (file) validateAndSetFile(file);
  };

  const handleVerify = async () => {
    if (!selectedFile) return;
    setIsProcessing(true);
    setCurrentStep(0);
    
    const stepInterval = setInterval(() => {
      setCurrentStep((prev) => (prev >= processingSteps.length - 1 ? prev : prev + 1));
    }, 700);

    try {
      const result = await apiService.verifyDocument(selectedFile, operatorId);
      setCurrentVerification(result);
      // Reset translation state for new document
      setShowTranslated(false);
      setTranslatedFields({});
      setDetectedLanguage('English');
      addNotification({ type: 'success', message: 'Document verified' });
      setSelectedFile(null);
    } catch (error) {
      addNotification({ type: 'error', message: 'Verification failed' });
    } finally {
      clearInterval(stepInterval);
      setIsProcessing(false);
      setCurrentStep(0);
    }
  };

  const handleDecision = async (decision: 'approved' | 'review' | 'rejected') => {
    if (!currentVerification) return;
    try {
      await apiService.submitCorrection(currentVerification.doc_id, decision);
      addNotification({ type: 'success', message: `Document ${decision}` });
      setCurrentVerification(null);
      if (decision === 'approved') {
        navigate('/digital-wallet');
      }
    } catch {
      addNotification({ type: 'error', message: 'Failed to submit decision' });
    }
  };

  return (
    <div className="space-y-8">
      {/* Header */}
      <div className="flex items-end justify-between">
        <div>
          <Label>DOCUMENT VERIFICATION</Label>
          <h1 className="text-display text-5xl mt-2">DASHBOARD</h1>
        </div>
        <BrutalistBadge variant="outline">OPERATOR: {operatorId}</BrutalistBadge>
      </div>

      {/* Stats */}
      <div className="grid grid-cols-4 gap-6">
        <StatCard label="TOTAL VERIFIED" value={stats.totalVerified.toString()} />
        <StatCard label="AUTO-APPROVED" value={stats.totalAutoApproved.toString()} />
        <StatCard label="UNDER REVIEW" value={stats.totalUnderReview.toString()} />
        <StatCard label="FLAGGED" value={stats.totalFlagged.toString()} />
      </div>

      {/* Main Content */}
      {!currentVerification ? (
        /* Upload Section */
        <div
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
        >
          <BrutalistCard className={cn(
            "p-12 transition-all duration-200",
            isDragging && "border-accent shadow-[6px_6px_0px_0px_#0066FF]"
          )}>
            <div className="max-w-xl mx-auto text-center">
              <div className={cn(
                "w-20 h-20 mx-auto mb-6 flex items-center justify-center transition-colors",
                isDragging ? "bg-accent" : "bg-near-black"
              )}>
                <Upload className="w-10 h-10 text-cream" />
              </div>
              <Label className="block mb-2">
                {isDragging ? 'DROP FILE HERE' : 'UPLOAD DOCUMENT'}
              </Label>
              <p className="font-mono text-sm text-dark-gray mb-8">
                Drag and drop or click to select. Supported: JPG, PNG, PDF (Max 10MB)
              </p>
              
              <input
                ref={fileInputRef}
                type="file"
                accept="image/jpeg,image/png,application/pdf"
                onChange={(e) => {
                  if (e.target.files?.[0]) {
                    validateAndSetFile(e.target.files[0]);
                  }
                  e.target.value = '';
                }}
                className="hidden"
              />
              
              {!selectedFile ? (
                <BrutalistButton 
                  variant="accent" 
                  onClick={() => fileInputRef.current?.click()}
                >
                  SELECT FILE
                </BrutalistButton>
              ) : (
                <div className="space-y-4">
                  <div className="flex items-center gap-3 justify-center">
                    <FileText className="w-5 h-5" />
                    <span className="font-mono text-sm">{selectedFile.name}</span>
                    <span className="font-mono text-xs text-dark-gray">
                      ({(selectedFile.size / 1024 / 1024).toFixed(2)} MB)
                    </span>
                  </div>
                  
                  {isProcessing ? (
                    <div className="space-y-3">
                      <div className="flex items-center justify-center gap-2">
                        <Loader2 className="w-4 h-4 animate-spin" />
                        <span className="font-mono text-xs uppercase">
                          {processingSteps[currentStep]}
                        </span>
                      </div>
                      <div className="w-full bg-cream border-2 border-near-black h-2">
                        <div 
                          className="bg-accent h-full transition-all duration-300"
                          style={{ width: `${((currentStep + 1) / processingSteps.length) * 100}%` }}
                        />
                      </div>
                    </div>
                  ) : (
                    <div className="flex gap-3 justify-center">
                      <BrutalistButton variant="outline" onClick={() => setSelectedFile(null)}>
                        CANCEL
                      </BrutalistButton>
                      <BrutalistButton variant="accent" onClick={handleVerify}>
                        VERIFY DOCUMENT
                      </BrutalistButton>
                    </div>
                  )}
                </div>
              )}
            </div>
          </BrutalistCard>
        </div>
      ) : (
        /* Results Section */
        <div className="space-y-6">
          {/* Document Header */}
          <BrutalistCard className="flex items-center justify-between">
            <div>
              <Label className="block mb-1">DOCUMENT ID</Label>
              <div className="font-mono text-lg">{currentVerification.doc_id}</div>
            </div>
            <div className="flex items-center gap-4">
              <BrutalistBadge 
                variant={currentVerification.status === 'auto_approved' ? 'accent' : 'outline'}
              >
                {currentVerification.status?.toUpperCase() || 'PENDING'}
              </BrutalistBadge>
              <BrutalistButton variant="outline" onClick={() => setCurrentVerification(null)}>
                NEW DOCUMENT
              </BrutalistButton>
            </div>
          </BrutalistCard>

          <div className="grid grid-cols-3 gap-6">
            {/* Extracted Fields - Enhanced */}
            <div className="col-span-2 space-y-6">
              {/* Summary Bar */}
              <BrutalistCard className="flex items-center justify-between p-4">
                <div className="flex items-center gap-4">
                  <div className="w-12 h-12 bg-accent flex items-center justify-center">
                    <FileText className="w-6 h-6 text-white" />
                  </div>
                  <div>
                    <Label className="block mb-0">EXTRACTED DATA</Label>
                    <p className="font-mono text-sm text-dark-gray">
                      {Object.keys(currentVerification.fields || {}).length} fields detected
                    </p>
                  </div>
                </div>

                <div className="flex items-center gap-4">
                  {/* Language toggle */}
                  <div className="flex flex-col items-end gap-1">
                    {isMultilingual && (
                      <div className="flex items-center gap-1 px-2 py-0.5 border border-amber-400 bg-amber-50">
                        <Globe2 size={10} className="text-amber-600" />
                        <span className="font-mono text-[9px] text-amber-700 uppercase">
                          {multilingual?.detected_language || detectedLanguage}
                        </span>
                      </div>
                    )}
                    <button
                      onClick={handleToggleLanguage}
                      disabled={isTranslating}
                      className={cn(
                        "flex items-center gap-1.5 px-3 py-1.5 border-2 font-mono text-[10px] uppercase tracking-wider transition-colors",
                        showTranslated
                          ? "border-accent bg-accent text-white"
                          : "border-near-black bg-cream text-near-black hover:bg-near-black hover:text-cream"
                      )}
                    >
                      {isTranslating ? <Loader2 size={11} className="animate-spin" /> : <Languages size={11} />}
                      {showTranslated ? 'Original' : 'English'}
                    </button>
                  </div>

                  <div className="text-right">
                    <div className="font-mono text-xs text-dark-gray mb-1">OVERALL CONFIDENCE</div>
                    <div className={cn(
                      "font-display text-3xl",
                      (currentVerification.ocr_confidence || 0) >= 80 ? 'text-accent' :
                      (currentVerification.ocr_confidence || 0) >= 60 ? 'text-amber-600' : 'text-red-500'
                    )}>
                      {confidenceLabel(currentVerification.ocr_confidence)}
                    </div>
                  </div>
                </div>
              </BrutalistCard>

              {/* Translation notice banner */}
              {showTranslated && Object.keys(translatedFields).length > 0 && (
                <div className="flex items-center gap-2 px-4 py-2 border-2 border-amber-400 bg-amber-50">
                  <Languages size={13} className="text-amber-600 shrink-0" />
                  <p className="font-mono text-[10px] text-amber-700 uppercase tracking-wide flex-1">
                    Showing English translation — original language: <strong>{detectedLanguage}</strong>.
                    Values are cross-validated with document structure via AI.
                  </p>
                  <button
                    onClick={() => setShowTranslated(false)}
                    className="font-mono text-[10px] underline text-amber-700 shrink-0"
                  >
                    Show original
                  </button>
                </div>
              )}

              {/* Grouped Fields */}
              {Object.entries(fieldCategories).map(([category, fieldKeys]) => {
                const categoryFields = Object.entries(currentVerification.fields || {})
                  .filter(([key]) => fieldKeys.some(fk => key.toLowerCase().includes(fk)));
                
                if (categoryFields.length === 0) return null;
                
                return (
                  <BrutalistCard key={category} className="p-6">
                    <div className="flex items-center gap-2 mb-4 pb-4 border-b-2 border-light-gray">
                      <div className="w-1 h-6 bg-accent" />
                      <h3 className="font-display text-lg">{category}</h3>
                    </div>
                    
                    <div className="grid gap-4">
                      {categoryFields.map(([key, field]: [string, any]) => {
                        const Icon = fieldIcons[key.toLowerCase()] || FileText;
                        const confidence = field?.confidence || 0;
                        const isHighConfidence = confidence >= 80;
                        const isMediumConfidence = confidence >= 60;
                        
                        return (
                          <div key={key} className="flex items-start gap-4 p-4 bg-cream border border-light-gray hover:border-near-black transition-colors">
                            {/* Icon */}
                            <div className={cn(
                              "w-10 h-10 flex items-center justify-center flex-shrink-0",
                              isHighConfidence ? "bg-near-black text-cream" : 
                              isMediumConfidence ? "bg-amber-100 text-amber-800" : "bg-red-100 text-red-800"
                            )}>
                              <Icon className="w-5 h-5" />
                            </div>
                            
                            {/* Content */}
                            <div className="flex-1 min-w-0">
                              <div className="flex items-center gap-2 mb-1">
                                <span className="font-mono text-[10px] uppercase tracking-wider text-dark-gray">
                                  {prettyFieldName(key)}
                                </span>
                                {isHighConfidence && <CheckCircle className="w-3 h-3 text-accent" />}
                                {showTranslated && translatedFields[key] && (
                                  <span className="text-[8px] bg-amber-100 text-amber-700 px-1 border border-amber-300 font-mono">EN</span>
                                )}
                              </div>
                              <div className="font-mono text-lg font-medium truncate">
                                {getFieldValue(key, field?.value || '') || '—'}
                              </div>
                              {showTranslated && translatedFields[key] && field?.value && field.value !== translatedFields[key] && (
                                <div className="font-mono text-[10px] text-dark-gray mt-0.5 truncate">
                                  Original: {field.value}
                                </div>
                              )}
                            </div>
                            
                            {/* Confidence */}
                            <div className="text-right flex-shrink-0">
                              <div className={cn(
                                "font-mono text-xs font-bold",
                                isHighConfidence ? 'text-accent' : 
                                isMediumConfidence ? 'text-amber-600' : 'text-red-500'
                              )}>
                                {confidenceLabel(confidence)}
                              </div>
                              <div className="font-mono text-[10px] text-dark-gray uppercase">
                                Confidence
                              </div>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </BrutalistCard>
                );
              })}

              {/* Other Fields (not in categories) */}
              {(() => {
                const categorizedFields = Object.values(fieldCategories).flat();
                const otherFields = Object.entries(currentVerification.fields || {})
                  .filter(([key]) => !categorizedFields.some(fk => key.toLowerCase().includes(fk)));
                
                if (otherFields.length === 0) return null;
                
                return (
                  <BrutalistCard className="p-6">
                    <div className="flex items-center gap-2 mb-4 pb-4 border-b-2 border-light-gray">
                      <div className="w-1 h-6 bg-dark-gray" />
                      <h3 className="font-display text-lg">OTHER FIELDS</h3>
                    </div>
                    
                    <div className="grid gap-4">
                      {otherFields.map(([key, field]: [string, any]) => {
                        const confidence = field?.confidence || 0;
                        return (
                          <div key={key} className="flex items-start gap-4 p-4 bg-cream border border-light-gray">
                            <div className="w-10 h-10 bg-off-white flex items-center justify-center flex-shrink-0">
                              <FileText className="w-5 h-5 text-dark-gray" />
                            </div>
                            <div className="flex-1 min-w-0">
                              <div className="flex items-center gap-2 mb-1">
                                <span className="font-mono text-[10px] uppercase tracking-wider text-dark-gray">
                                  {prettyFieldName(key)}
                                </span>
                                {showTranslated && translatedFields[key] && (
                                  <span className="text-[8px] bg-amber-100 text-amber-700 px-1 border border-amber-300 font-mono">EN</span>
                                )}
                              </div>
                              <div className="font-mono text-lg font-medium truncate">
                                {getFieldValue(key, field?.value || '') || '—'}
                              </div>
                            </div>
                            <div className="text-right">
                              <div className="font-mono text-xs font-bold">
                                {confidenceLabel(confidence)}
                              </div>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </BrutalistCard>
                );
              })()}
            </div>

            {/* Validation & Actions */}
            <div className="space-y-6">
              {/* Document Quality Score */}
              <BrutalistCard className="p-6">
                <Label className="block mb-4">DOCUMENT QUALITY</Label>
                <div className="flex items-center gap-4 mb-4">
                  <div className={cn(
                    "w-16 h-16 flex items-center justify-center text-2xl font-bold font-display",
                    (currentVerification.ocr_confidence || 0) >= 80 ? "bg-accent text-white" :
                    (currentVerification.ocr_confidence || 0) >= 60 ? "bg-amber-500 text-white" : "bg-red-500 text-white"
                  )}>
                    {Math.round(currentVerification.ocr_confidence || 0)}
                  </div>
                  <div>
                    <div className="font-mono text-xs text-dark-gray uppercase">Quality Score</div>
                    <div className="font-mono text-sm">
                      {(currentVerification.ocr_confidence || 0) >= 80 ? 'High Confidence' :
                       (currentVerification.ocr_confidence || 0) >= 60 ? 'Medium Confidence' : 'Low Confidence'}
                    </div>
                  </div>
                </div>
                <div className="w-full bg-cream border border-light-gray h-3">
                  <div 
                    className={cn(
                      "h-full transition-all duration-500",
                      (currentVerification.ocr_confidence || 0) >= 80 ? "bg-accent" :
                      (currentVerification.ocr_confidence || 0) >= 60 ? "bg-amber-500" : "bg-red-500"
                    )}
                    style={{ width: `${currentVerification.ocr_confidence || 0}%` }}
                  />
                </div>
              </BrutalistCard>

              {/* PAN Generation Info - NEW */}
              {currentVerification.authenticity?.detailed_checks?.some((c: any) => c.name.includes('Generation')) && (
                <BrutalistCard className="p-6">
                  <Label className="block mb-4">PAN CARD GENERATION</Label>
                  
                  {(() => {
                    const genCheck = currentVerification.authenticity.detailed_checks.find((c: any) => c.name === 'Generation Classification');
                    const genFeatures = currentVerification.authenticity.detailed_checks.find((c: any) => c.name === 'Generation Features');
                    const photoCheck = currentVerification.authenticity.detailed_checks.find((c: any) => c.name.includes('Photo Integrity'));
                    
                    // Extract generation number from details
                    const genMatch = genCheck?.details?.match(/Gen (\d)/);
                    const genNum = genMatch ? parseInt(genMatch[1]) : 0;
                    
                    const genNames: Record<number, string> = {
                      1: "Legacy (Pre-2005)",
                      2: "Hologram Era (2005-2017)",
                      3: "Enhanced QR (2017-2024)",
                      4: "PAN 2.0 (2025+)"
                    };
                    
                    const genColors: Record<number, string> = {
                      1: "bg-red-100 text-red-800 border-red-300",
                      2: "bg-amber-100 text-amber-800 border-amber-300",
                      3: "bg-blue-100 text-blue-800 border-blue-300",
                      4: "bg-green-100 text-green-800 border-green-300"
                    };
                    
                    return (
                      <div className="space-y-4">
                        {/* Generation Badge */}
                        <div className={cn(
                          "p-4 border-2",
                          genColors[genNum] || "bg-gray-100 text-gray-800 border-gray-300"
                        )}>
                          <div className="flex items-center gap-3">
                            <div className="font-display text-4xl">Gen {genNum}</div>
                            <div>
                              <div className="font-mono text-sm font-bold">{genNames[genNum] || "Unknown"}</div>
                              <div className="font-mono text-xs opacity-75">
                                {genCheck?.passed ? '✓ Features consistent' : '✗ Anachronism detected'}
                              </div>
                            </div>
                          </div>
                        </div>
                        
                        {/* Expected Features */}
                        {genFeatures && (
                          <div className="p-3 bg-cream border border-light-gray">
                            <div className="font-mono text-xs text-dark-gray uppercase mb-2">Expected Features</div>
                            <div className="font-mono text-sm">
                              {genFeatures.details}
                            </div>
                          </div>
                        )}
                        
                        {/* Photo Integrity */}
                        {photoCheck && (
                          <div className={cn(
                            "p-3 border-l-4",
                            photoCheck.passed ? "border-green-500 bg-green-50" : "border-red-500 bg-red-50"
                          )}>
                            <div className="flex items-center gap-2">
                              {photoCheck.passed ? (
                                <CheckCircle className="w-4 h-4 text-green-600" />
                              ) : (
                                <AlertTriangle className="w-4 h-4 text-red-600" />
                              )}
                              <span className="font-mono text-xs font-bold">PHOTO INTEGRITY</span>
                            </div>
                            <div className="font-mono text-xs mt-1 text-dark-gray">
                              {photoCheck.details}
                            </div>
                          </div>
                        )}
                        
                        {/* Generation Timeline Info */}
                        <div className="text-xs font-mono text-dark-gray space-y-1">
                          <div>• Gen 1 (Pre-2005): No hologram, photo right, paper</div>
                          <div>• Gen 2 (2005-2017): Hologram top-left, photo right</div>
                          <div>• Gen 3 (2017-2024): Photo left, QR code, enhanced</div>
                          <div>• Gen 4 (2025+): PAN 2.0, signed QR, PVC</div>
                        </div>
                      </div>
                    );
                  })()}
                </BrutalistCard>
              )}

              {/* Authenticity Score - NEW */}
              {currentVerification.authenticity && (
                <BrutalistCard className="p-6">
                  <Label className="block mb-4">AUTHENTICITY VERIFICATION</Label>
                  
                  {/* Overall Score */}
                  <div className="flex items-center gap-4 mb-6">
                    <div className={cn(
                      "w-20 h-20 flex items-center justify-center text-3xl font-bold font-display",
                      (currentVerification.authenticity.score || 0) >= 0.8 ? "bg-accent text-white" :
                      (currentVerification.authenticity.score || 0) >= 0.6 ? "bg-amber-500 text-white" : "bg-red-500 text-white"
                    )}>
                      {currentVerification.authenticity.grade || '?'}
                    </div>
                    <div className="flex-1">
                      <div className="flex items-center gap-2 mb-1">
                        <span className="font-mono text-xs text-dark-gray uppercase">Overall Score</span>
                        <span className="font-display text-2xl">
                          {Math.round((currentVerification.authenticity.score || 0) * 100)}%
                        </span>
                      </div>
                      <div className="font-mono text-sm">
                        {currentVerification.authenticity.is_authentic ? (
                          <span className="text-accent font-bold">✓ LIKELY ORIGINAL</span>
                        ) : (
                          <span className="text-red-500 font-bold">✗ SUSPICIOUS/FAKE</span>
                        )}
                      </div>
                    </div>
                  </div>
                  
                  {/* Component Scores */}
                  {currentVerification.authenticity.scoring_breakdown && (
                    <div className="space-y-3 mb-4">
                      <div className="font-mono text-xs text-dark-gray uppercase mb-2">Component Breakdown</div>
                      
                      {/* QR Validation */}
                      <div className="space-y-1">
                        <div className="flex justify-between font-mono text-xs">
                          <span>QR Signature (40%)</span>
                          <span>{Math.round((currentVerification.authenticity.scoring_breakdown.qr_signature?.score || 0) * 100)}%</span>
                        </div>
                        <div className="w-full bg-cream border border-light-gray h-2">
                          <div 
                            className="bg-purple-500 h-full transition-all duration-500"
                            style={{ width: `${(currentVerification.authenticity.scoring_breakdown.qr_signature?.score || 0) * 100}%` }}
                          />
                        </div>
                      </div>
                      
                      {/* Data Consistency */}
                      <div className="space-y-1">
                        <div className="flex justify-between font-mono text-xs">
                          <span>Data Mismatch (30%)</span>
                          <span>{Math.round((currentVerification.authenticity.scoring_breakdown.data_mismatch?.score || 0) * 100)}%</span>
                        </div>
                        <div className="w-full bg-cream border border-light-gray h-2">
                          <div 
                            className="bg-blue-500 h-full transition-all duration-500"
                            style={{ width: `${(currentVerification.authenticity.scoring_breakdown.data_mismatch?.score || 0) * 100}%` }}
                          />
                        </div>
                      </div>
                      
                      {/* Hologram */}
                      <div className="space-y-1">
                        <div className="flex justify-between font-mono text-xs">
                          <span>Hologram Glint (15%)</span>
                          <span>{Math.round((currentVerification.authenticity.scoring_breakdown.hologram_glint?.score || 0) * 100)}%</span>
                        </div>
                        <div className="w-full bg-cream border border-light-gray h-2">
                          <div 
                            className="bg-amber-500 h-full transition-all duration-500"
                            style={{ width: `${(currentVerification.authenticity.scoring_breakdown.hologram_glint?.score || 0) * 100}%` }}
                          />
                        </div>
                      </div>
                      
                      {/* Physical Integrity */}
                      <div className="space-y-1">
                        <div className="flex justify-between font-mono text-xs">
                          <span>Edge Depth (15%)</span>
                          <span>{Math.round((currentVerification.authenticity.scoring_breakdown.edge_depth?.score || 0) * 100)}%</span>
                        </div>
                        <div className="w-full bg-cream border border-light-gray h-2">
                          <div 
                            className="bg-green-500 h-full transition-all duration-500"
                            style={{ width: `${(currentVerification.authenticity.scoring_breakdown.edge_depth?.score || 0) * 100}%` }}
                          />
                        </div>
                      </div>
                    </div>
                  )}
                  
                  {/* Validation Details */}
                  {currentVerification.authenticity.validation_details && (
                    <div className="space-y-2 mt-4 pt-4 border-t border-light-gray">
                      {/* QR Validation */}
                      {currentVerification.authenticity.validation_details.qr_validation && (
                        <div className={cn(
                          "p-3 border-l-4",
                          currentVerification.authenticity.validation_details.qr_validation.passed ? 
                            "border-purple-500 bg-purple-50" : "border-red-500 bg-red-50"
                        )}>
                          <div className="flex items-center gap-2">
                            {currentVerification.authenticity.validation_details.qr_validation.passed ? (
                              <CheckCircle className="w-4 h-4 text-purple-600" />
                            ) : (
                              <AlertTriangle className="w-4 h-4 text-red-600" />
                            )}
                            <span className="font-mono text-xs font-bold">QR CODE</span>
                          </div>
                          <div className="font-mono text-xs mt-1 text-dark-gray">
                            {currentVerification.authenticity.validation_details.qr_validation.details}
                          </div>
                        </div>
                      )}
                      
                      {/* Hologram Validation */}
                      {currentVerification.authenticity.validation_details.hologram_validation && (
                        <div className={cn(
                          "p-3 border-l-4",
                          currentVerification.authenticity.validation_details.hologram_validation.passed ? 
                            "border-amber-500 bg-amber-50" : "border-red-500 bg-red-50"
                        )}>
                          <div className="flex items-center gap-2">
                            {currentVerification.authenticity.validation_details.hologram_validation.passed ? (
                              <CheckCircle className="w-4 h-4 text-amber-600" />
                            ) : (
                              <AlertTriangle className="w-4 h-4 text-red-600" />
                            )}
                            <span className="font-mono text-xs font-bold">HOLOGRAM</span>
                          </div>
                          <div className="font-mono text-xs mt-1 text-dark-gray">
                            {currentVerification.authenticity.validation_details.hologram_validation.details}
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                  
                  {/* Critical Failures */}
                  {currentVerification.authenticity.critical_failures?.length > 0 && (
                    <div className="mt-4 p-3 border-2 border-red-500 bg-red-50">
                      <div className="font-mono text-xs font-bold text-red-600 mb-2">CRITICAL FAILURES</div>
                      {currentVerification.authenticity.critical_failures.map((failure: string, idx: number) => (
                        <div key={idx} className="font-mono text-xs text-red-600">• {failure}</div>
                      ))}
                    </div>
                  )}
                </BrutalistCard>
              )}

              {/* Validation Checks */}
              <BrutalistCard className="p-6">
                <Label className="block mb-4">VALIDATION CHECKS</Label>
                <div className="space-y-3">
                  {/* Overall Valid */}
                  <div className={cn(
                    "flex items-center gap-3 p-3 border-2",
                    currentVerification.validation?.valid ? 
                      "border-accent bg-accent/5" : "border-amber-500 bg-amber-50"
                  )}>
                    {currentVerification.validation?.valid ? (
                      <CheckCircle className="w-6 h-6 text-accent" />
                    ) : (
                      <AlertTriangle className="w-6 h-6 text-amber-600" />
                    )}
                    <div className="flex-1">
                      <div className="font-mono text-sm font-bold">
                        {currentVerification.validation?.valid ? 'ALL CHECKS PASSED' : 'REVIEW REQUIRED'}
                      </div>
                      <div className="font-mono text-xs text-dark-gray">
                        {currentVerification.validation?.valid ? 
                          'Document meets all validation criteria' : 
                          'Some fields need manual verification'}
                      </div>
                    </div>
                  </div>
                  
                  {/* Advanced Tampering Analysis */}
                  {currentVerification.tamper && (
                    <div className="space-y-4">
                      {/* Tampering Score Header */}
                      <div className={cn(
                        "p-4 border-2",
                        currentVerification.tamper.severity === 'clean' ? "border-green-500 bg-green-50" :
                        currentVerification.tamper.severity === 'suspicious' ? "border-amber-500 bg-amber-50" :
                        currentVerification.tamper.severity === 'likely_tampered' ? "border-orange-500 bg-orange-50" :
                        "border-red-500 bg-red-50"
                      )}>
                        <div className="flex items-center gap-4">
                          <div className={cn(
                            "w-16 h-16 flex items-center justify-center text-2xl font-bold font-display",
                            currentVerification.tamper.severity === 'clean' ? "bg-green-500 text-white" :
                            currentVerification.tamper.severity === 'suspicious' ? "bg-amber-500 text-white" :
                            currentVerification.tamper.severity === 'likely_tampered' ? "bg-orange-500 text-white" :
                            "bg-red-500 text-white"
                          )}>
                            {Math.round(currentVerification.tamper.tampering_score || 0)}%
                          </div>
                          <div className="flex-1">
                            <div className="font-mono text-xs uppercase mb-1">
                              {currentVerification.tamper.severity === 'clean' ? '✓ NO TAMPERING' :
                               currentVerification.tamper.severity === 'suspicious' ? '⚠ SUSPICIOUS' :
                               currentVerification.tamper.severity === 'likely_tampered' ? '✗ LIKELY TAMPERED' :
                               '✗ DEFINITELY TAMPERED'}
                            </div>
                            <div className="font-mono text-sm text-dark-gray">
                              {currentVerification.tamper.tampering_type || 'Analysis complete'}
                            </div>
                          </div>
                        </div>
                        
                        {/* Tampering Progress Bar */}
                        <div className="mt-3">
                          <div className="w-full bg-cream border border-light-gray h-3">
                            <div 
                              className={cn(
                                "h-full transition-all duration-500",
                                currentVerification.tamper.severity === 'clean' ? "bg-green-500" :
                                currentVerification.tamper.severity === 'suspicious' ? "bg-amber-500" :
                                currentVerification.tamper.severity === 'likely_tampered' ? "bg-orange-500" :
                                "bg-red-500"
                              )}
                              style={{ width: `${currentVerification.tamper.tampering_score || 0}%` }}
                            />
                          </div>
                          <div className="flex justify-between font-mono text-[10px] text-dark-gray mt-1">
                            <span>Clean</span>
                            <span>Suspicious</span>
                            <span>Tampered</span>
                          </div>
                        </div>
                      </div>
                      
                      {/* Layer Analysis */}
                      {currentVerification.tamper.layer_analysis && (
                        <div className="space-y-2">
                          <div className="font-mono text-xs text-dark-gray uppercase">Hybrid Pipeline Analysis</div>
                          
                          {/* SSIM */}
                          <div className="p-2 bg-cream border border-light-gray">
                            <div className="flex justify-between font-mono text-xs mb-1">
                              <span>Layer 1: Structural (SSIM)</span>
                              <span>{Math.round((currentVerification.tamper.layer_analysis.ssim?.tampering_likelihood || 0))}%</span>
                            </div>
                            <div className="w-full bg-light-gray h-1.5">
                              <div 
                                className="bg-blue-500 h-full"
                                style={{ width: `${currentVerification.tamper.layer_analysis.ssim?.tampering_likelihood || 0}%` }}
                              />
                            </div>
                          </div>
                          
                          {/* ELA */}
                          <div className="p-2 bg-cream border border-light-gray">
                            <div className="flex justify-between font-mono text-xs mb-1">
                              <span>Layer 2: Compression (ELA)</span>
                              <span>{Math.round((currentVerification.tamper.layer_analysis.ela?.tampering_likelihood || 0))}%</span>
                            </div>
                            <div className="w-full bg-light-gray h-1.5">
                              <div 
                                className="bg-purple-500 h-full"
                                style={{ width: `${currentVerification.tamper.layer_analysis.ela?.tampering_likelihood || 0}%` }}
                              />
                            </div>
                          </div>
                          
                          {/* Noise */}
                          <div className="p-2 bg-cream border border-light-gray">
                            <div className="flex justify-between font-mono text-xs mb-1">
                              <span>Layer 3: Noise Analysis</span>
                              <span>{Math.round((currentVerification.tamper.layer_analysis.noise?.tampering_likelihood || 0))}%</span>
                            </div>
                            <div className="w-full bg-light-gray h-1.5">
                              <div 
                                className="bg-amber-500 h-full"
                                style={{ width: `${currentVerification.tamper.layer_analysis.noise?.tampering_likelihood || 0}%` }}
                              />
                            </div>
                          </div>
                          
                          {/* Physical */}
                          <div className="p-2 bg-cream border border-light-gray">
                            <div className="flex justify-between font-mono text-xs mb-1">
                              <span>Layer 4: Physical Damage</span>
                              <span>{Math.round((currentVerification.tamper.physical_damage_score || 0))}%</span>
                            </div>
                            <div className="w-full bg-light-gray h-1.5">
                              <div 
                                className="bg-gray-500 h-full"
                                style={{ width: `${currentVerification.tamper.physical_damage_score || 0}%` }}
                              />
                            </div>
                          </div>
                        </div>
                      )}
                      
                      {/* Tampering Indicators */}
                      {currentVerification.tamper.indicators && currentVerification.tamper.indicators.length > 0 && (
                        <div className="space-y-2">
                          <div className="font-mono text-xs text-dark-gray uppercase">Indicators</div>
                          {currentVerification.tamper.indicators.map((indicator: any, idx: number) => (
                            <div key={idx} className={cn(
                              "p-2 text-xs font-mono border-l-4",
                              indicator.type === 'critical' ? "border-red-500 bg-red-50 text-red-700" :
                              indicator.type === 'warning' ? "border-amber-500 bg-amber-50 text-amber-700" :
                              "border-blue-500 bg-blue-50 text-blue-700"
                            )}>
                              <div className="flex items-start gap-2">
                                {indicator.type === 'critical' ? <AlertTriangle className="w-3 h-3 mt-0.5 flex-shrink-0" /> :
                                 indicator.type === 'warning' ? <AlertTriangle className="w-3 h-3 mt-0.5 flex-shrink-0" /> :
                                 <CheckCircle className="w-3 h-3 mt-0.5 flex-shrink-0" />}
                                <div>
                                  <div className="font-bold">{indicator.message}</div>
                                  <div className="opacity-75">Confidence: {Math.round(indicator.confidence)}%</div>
                                </div>
                              </div>
                            </div>
                          ))}
                        </div>
                      )}
                      
                      {/* Physical Damage Note */}
                      {currentVerification.tamper.is_physically_damaged && (
                        <div className="p-3 border-2 border-blue-300 bg-blue-50">
                          <div className="flex items-center gap-2">
                            <Info className="w-4 h-4 text-blue-600" />
                            <span className="font-mono text-xs font-bold text-blue-700">PHYSICAL WEAR DETECTED</span>
                          </div>
                          <div className="font-mono text-xs text-blue-600 mt-1">
                            Document shows signs of physical damage (folds, stains, wear). 
                            This is NOT digital tampering - the document may still be authentic.
                          </div>
                        </div>
                      )}
                      
                      {/* Recommendation */}
                      {currentVerification.tamper.recommendation && (
                        <div className="p-3 bg-cream border border-light-gray">
                          <div className="font-mono text-xs text-dark-gray uppercase mb-1">Recommendation</div>
                          <div className="font-mono text-sm">{currentVerification.tamper.recommendation}</div>
                        </div>
                      )}
                    </div>
                  )}
                  
                  {/* Stamp Detection */}
                  {currentVerification.detection?.stamp_detected ? (
                    <div className="flex items-center gap-3 p-3 border-2 border-accent bg-accent/5">
                      <CheckCircle2 className="w-6 h-6 text-accent" />
                      <div className="flex-1">
                        <div className="font-mono text-sm font-bold">OFFICIAL STAMP FOUND</div>
                        <div className="font-mono text-xs text-dark-gray">
                          Government seal detected
                        </div>
                      </div>
                    </div>
                  ) : (
                    <div className="flex items-center gap-3 p-3 border border-light-gray bg-cream">
                      <X className="w-6 h-6 text-dark-gray" />
                      <div className="flex-1">
                        <div className="font-mono text-sm font-bold text-dark-gray">NO STAMP DETECTED</div>
                        <div className="font-mono text-xs text-dark-gray">
                          No official seal found
                        </div>
                      </div>
                    </div>
                  )}
                </div>
              </BrutalistCard>

              {/* Signature Detection - Professional Display */}
              {currentVerification.signature && (
                <BrutalistCard className="p-6">
                  <Label className="block mb-4">SIGNATURE</Label>
                  
                  {currentVerification.signature.detected ? (
                    <div className="space-y-4">
                      {/* Status Header */}
                      <div className={cn(
                        "flex items-center gap-3 p-3 border-l-4",
                        currentVerification.signature.confidence > 0.7 ? "border-green-500 bg-green-50/50" :
                        currentVerification.signature.confidence > 0.4 ? "border-amber-500 bg-amber-50/50" :
                        "border-red-500 bg-red-50/50"
                      )}>
                        {currentVerification.signature.confidence > 0.7 ? (
                          <CheckCircle className="w-5 h-5 text-green-600 flex-shrink-0" />
                        ) : currentVerification.signature.confidence > 0.4 ? (
                          <AlertTriangle className="w-5 h-5 text-amber-600 flex-shrink-0" />
                        ) : (
                          <X className="w-5 h-5 text-red-600 flex-shrink-0" />
                        )}
                        <div className="flex-1 min-w-0">
                          <div className="font-mono text-sm font-bold">
                            {currentVerification.signature.confidence > 0.7 ? 'Signature Verified' :
                             currentVerification.signature.confidence > 0.4 ? 'Signature Detected' :
                             'Signature Weak'}
                          </div>
                          <div className="font-mono text-xs text-dark-gray">
                            {Math.round(currentVerification.signature.confidence * 100)}% confidence • {currentVerification.signature.signature_type}
                          </div>
                        </div>
                      </div>
                      
                      {/* Signature Image - Clean Display */}
                      {currentVerification.signature.cropped_image && (
                        <div className="space-y-2">
                          <div className="flex items-center justify-between">
                            <span className="font-mono text-xs text-dark-gray uppercase">Extracted</span>
                            <span className="font-mono text-xs text-dark-gray">
                              Quality {Math.round(currentVerification.signature.quality_score * 100)}%
                            </span>
                          </div>
                          <div className="bg-white border border-light-gray p-4 flex items-center justify-center">
                            <img 
                              src={currentVerification.signature.cropped_image}
                              alt="Signature"
                              className="max-w-full max-h-[100px] object-contain"
                              style={{ 
                                filter: 'contrast(1.1)',
                                imageRendering: 'crisp-edges'
                              }}
                            />
                          </div>
                        </div>
                      )}
                      
                      {/* Compact Metrics */}
                      {currentVerification.signature.analysis && (
                        <div className="flex gap-2">
                          <div className="flex-1 text-center p-2 bg-cream border border-light-gray">
                            <div className="font-mono text-[10px] text-dark-gray uppercase">Strokes</div>
                            <div className="font-display text-sm">
                              {Math.round(currentVerification.signature.analysis.stroke_density * 100)}%
                            </div>
                          </div>
                          <div className="flex-1 text-center p-2 bg-cream border border-light-gray">
                            <div className="font-mono text-[10px] text-dark-gray uppercase">Ink</div>
                            <div className="font-display text-sm">
                              {Math.round(currentVerification.signature.analysis.ink_coverage * 100)}%
                            </div>
                          </div>
                          <div className="flex-1 text-center p-2 bg-cream border border-light-gray">
                            <div className="font-mono text-[10px] text-dark-gray uppercase">Sharp</div>
                            <div className="font-display text-sm">
                              {Math.round(currentVerification.signature.analysis.edge_sharpness * 100)}%
                            </div>
                          </div>
                        </div>
                      )}
                    </div>
                  ) : (
                    <div className="flex items-center gap-3 p-4 border-l-4 border-red-500 bg-red-50/50">
                      <X className="w-5 h-5 text-red-500 flex-shrink-0" />
                      <div className="flex-1">
                        <div className="font-mono text-sm font-bold text-red-600">Not Detected</div>
                        <div className="font-mono text-xs text-dark-gray">
                          {currentVerification.signature.message || 'No signature found'}
                        </div>
                      </div>
                    </div>
                  )}
                </BrutalistCard>
              )}

              {/* Actions */}
              <BrutalistCard>
                <Label className="block mb-4">ACTIONS</Label>
                <div className="space-y-3">
                  <BrutalistButton 
                    variant="accent" 
                    className="w-full"
                    onClick={() => handleDecision('approved')}
                  >
                    APPROVE
                  </BrutalistButton>
                  <BrutalistButton 
                    variant="outline" 
                    className="w-full"
                    onClick={() => handleDecision('review')}
                  >
                    FLAG FOR REVIEW
                  </BrutalistButton>
                  <BrutalistButton 
                    variant="solid" 
                    className="w-full bg-red-500 border-red-500"
                    onClick={() => handleDecision('rejected')}
                  >
                    REJECT
                  </BrutalistButton>
                </div>
              </BrutalistCard>

              {/* Export */}
              <BrutalistCard>
                <Label className="block mb-4">EXPORT</Label>
                <div className="flex gap-3 mb-4">
                  <BrutalistButton 
                    variant="outline" 
                    className="flex-1"
                    onClick={() => {
                      // Generate CSV from current verification data
                      const fields = currentVerification.fields || {};
                      const headers = ['Field', 'Value', 'Confidence', 'Valid'];
                      const rows = Object.entries(fields).map(([key, field]: [string, any]) => [
                        key,
                        field?.value || '',
                        `${field?.confidence || 0}%`,
                        field?.valid ? 'Yes' : 'No'
                      ]);
                      
                      // Add metadata rows
                      rows.push(['', '', '', '']);
                      rows.push(['Document ID', currentVerification.doc_id, '', '']);
                      rows.push(['Status', currentVerification.status, '', '']);
                      rows.push(['OCR Confidence', `${currentVerification.ocr_confidence}%`, '', '']);
                      
                      if (currentVerification.authenticity) {
                        rows.push(['Authenticity Score', `${Math.round((currentVerification.authenticity.score ?? 0) * 100)}%`, '', '']);
                        rows.push(['Grade', currentVerification.authenticity.grade ?? '', '', '']);
                      }
                      
                      const csvContent = [
                        headers.join(','),
                        ...rows.map(row => row.map(cell => `"${String(cell).replace(/"/g, '""')}"`).join(','))
                      ].join('\n');
                      
                      const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
                      const link = document.createElement('a');
                      link.href = URL.createObjectURL(blob);
                      link.download = `verification_${currentVerification.doc_id}.csv`;
                      document.body.appendChild(link);
                      link.click();
                      document.body.removeChild(link);
                    }}
                  >
                    CSV
                  </BrutalistButton>
                  <BrutalistButton 
                    variant="outline" 
                    className="flex-1"
                    onClick={() => {
                      // Generate JSON from current verification data
                      const exportData = {
                        doc_id: currentVerification.doc_id,
                        document_type: currentVerification.document_type,
                        status: currentVerification.status,
                        created_at: new Date().toISOString(),
                        fields: currentVerification.fields,
                        ocr_confidence: currentVerification.ocr_confidence,
                        validation: currentVerification.validation,
                        detection: currentVerification.detection,
                        authenticity: currentVerification.authenticity,
                        tamper: currentVerification.tamper,
                        reasoning: currentVerification.reasoning,
                      };
                      
                      const jsonContent = JSON.stringify(exportData, null, 2);
                      const blob = new Blob([jsonContent], { type: 'application/json;charset=utf-8;' });
                      const link = document.createElement('a');
                      link.href = URL.createObjectURL(blob);
                      link.download = `verification_${currentVerification.doc_id}.json`;
                      document.body.appendChild(link);
                      link.click();
                      document.body.removeChild(link);
                    }}
                  >
                    JSON
                  </BrutalistButton>
                </div>
                
                {/* Copy JSON to Clipboard */}
                <div className="border-t border-light-gray pt-4">
                  <Label className="block mb-2 text-xs">COPY JSON TO CLIPBOARD</Label>
                  <div className="flex gap-2">
                    <div className="flex-1 bg-cream border border-light-gray p-2 font-mono text-xs truncate text-dark-gray">
                      {`{ "doc_id": "${currentVerification.doc_id}", ... }`}
                    </div>
                    <BrutalistButton 
                      variant="solid"
                      className="px-4"
                      onClick={() => {
                        const exportData = {
                          doc_id: currentVerification.doc_id,
                          document_type: currentVerification.document_type,
                          status: currentVerification.status,
                          created_at: new Date().toISOString(),
                          fields: currentVerification.fields,
                          ocr_confidence: currentVerification.ocr_confidence,
                          validation: currentVerification.validation,
                          detection: currentVerification.detection,
                          authenticity: currentVerification.authenticity,
                          tamper: currentVerification.tamper,
                          reasoning: currentVerification.reasoning,
                        };
                        
                        navigator.clipboard.writeText(JSON.stringify(exportData, null, 2)).then(() => {
                          addNotification({ type: 'success', message: 'JSON copied to clipboard!' });
                        }).catch(() => {
                          addNotification({ type: 'error', message: 'Failed to copy to clipboard' });
                        });
                      }}
                    >
                      COPY
                    </BrutalistButton>
                  </div>
                </div>
              </BrutalistCard>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
