// Document Types
export interface DocumentField {
  value: string;
  confidence: number;
  valid: boolean;
}

export interface DocumentFields {
  [key: string]: DocumentField;
}

export interface ValidationResult {
  valid: boolean;
  field_results: {
    [key: string]: boolean;
  };
  errors: string[];
}

export interface DetectionResult {
  stamp_detected: boolean;
  stamp_location?: {
    x: number;
    y: number;
    width: number;
    height: number;
  };
  signature_detected: boolean;
  signature_location?: {
    x: number;
    y: number;
    width: number;
    height: number;
  };
  qr_code: {
    present: boolean;
    data?: string;
    status: 'AUTHENTIC' | 'MISMATCH' | 'NOT_FOUND';
  };
}

export interface AuthenticityResult {
  blur_check: {
    score: number;
    is_blurry: boolean;
  };
  ela_check: {
    score: number;
    tampering_detected: boolean;
  };
  hologram_check: {
    consistent: boolean;
    confidence: number;
  };
  moire_check: {
    detected: boolean;
    confidence: number;
  };
  overall: 'AUTHENTIC' | 'SUSPICIOUS' | 'LIKELY_FAKE';
  score?: number;
  grade?: string;
  detailed_checks?: Array<{ name: string; passed: boolean; details?: string }>;
  [key: string]: any;
}

export interface TamperResult {
  is_suspicious: boolean;
  is_duplicate: boolean;
  exif_anomaly: boolean;
  flags: string[];
  severity?: string;
  tampering_type?: string;
  tampering_score?: number;
  layer_analysis?: any;
  physical_damage_score?: number;
  indicators?: any[];
  is_physically_damaged?: boolean;
  recommendation?: string;
  [key: string]: any;
}

export interface ReasoningResult {
  classification_reason: string;
  validation_explanation: string;
  ai_verdict?: string;
  recommendation: 'APPROVE' | 'REVIEW' | 'REJECT';
  recommendation_reason: string;
}

export interface SignatureResult {
  detected: boolean;
  confidence: number;
  zone?: string;
  color_type?: string;
  signature_type?: string;
  analysis?: any;
  coordinates?: {
    x: number;
    y: number;
    width: number;
    height: number;
    pixel_x: number;
    pixel_y: number;
    pixel_width: number;
    pixel_height: number;
  };
  cropped_image?: string;
  quality_score: number;
  ink_coverage?: number;
  stroke_count?: number;
  message?: string;
  debug?: string;
  [key: string]: any;
}

export interface VerificationResult {
  doc_id: string;
  document_type: string;
  status: 'pending' | 'auto_approved' | 'review' | 'flagged' | 'approved' | 'rejected';
  fields: DocumentFields;
  ocr_confidence: number;       // 0-100
  validation: ValidationResult;
  detection: DetectionResult;
  authenticity: AuthenticityResult;
  tamper: TamperResult;
  reasoning: ReasoningResult;
  signature?: SignatureResult;
  raw_response: any;
}

export interface QueueItem {
  doc_id: string;
  document_type: string;
  status: string;
  ocr_confidence: number;
  qr_authentic: boolean;
  blur_status: 'sharp' | 'blurry';
  stamp_detected: boolean;
  created_at: string;
}

export interface AnalyticsData {
  total_processed: number;
  approval_rate: number;
  avg_ocr_confidence: number;
  auto_approved_percentage: number;
  fraud_detections: number;
  status_breakdown: {
    [key: string]: number;
  };
  document_types: {
    [key: string]: number;
  };
  ocr_confidence_trend: {
    date: string;
    confidence: number;
  }[];
  authenticity_checks: {
    check: string;
    passed: number;
    failed: number;
  }[];
}

export interface OfflineStatus {
  online: boolean;
  pending_sync: number;
  last_sync?: string;
}

export interface SyncResult {
  synced: number;
  failed: number;
  errors?: string[];
}

export interface HealthStatus {
  supabase: boolean;
  ocr_engine: boolean;
  disk_space: {
    total: number;
    used: number;
    free: number;
  };
  groq_ai: boolean;
  overall: 'healthy' | 'degraded' | 'unhealthy';
}

export interface Settings {
  apiBaseUrl: string;
  defaultOperatorId: string;
}
