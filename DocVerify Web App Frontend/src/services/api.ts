import axios from 'axios';
import type { AxiosInstance, AxiosError } from 'axios';
import type {
  ReasoningResult,
  VerificationResult,
  QueueItem,
  OfflineStatus,
  SyncResult,
  HealthStatus,
} from '@/types';

function mapQrStatus(verdict?: string): 'AUTHENTIC' | 'MISMATCH' | 'NOT_FOUND' {
  const v = String(verdict || '').toUpperCase();
  if (v === 'AUTHENTIC') return 'AUTHENTIC';
  if (v === 'MISMATCH') return 'MISMATCH';
  return 'NOT_FOUND';
}

function toPercent(value: unknown): number {
  const n = Number(value ?? 0);
  if (!Number.isFinite(n)) return 0;
  return n <= 1 ? Math.round(n * 100) : Math.round(n);
}

function normalizeVerificationResult(raw: any): VerificationResult {
  const extracted = raw?.fields || raw?.extracted_fields || {};
  const validation = raw?.validation || {};
  const validationResults = validation?.validation_results || {};
  const fieldResults: Record<string, boolean> = {};
  Object.keys(extracted).forEach((k) => {
    const v = validationResults?.[k] || extracted?.[k];
    fieldResults[k] = typeof v?.valid === 'boolean' ? v.valid : true;
  });

  const fields: Record<string, { value: string; confidence: number; valid: boolean }> = {};
  Object.entries(extracted).forEach(([k, v]: [string, any]) => {
    fields[k] = {
      value: String(v?.value ?? ''),
      confidence: toPercent(v?.confidence),
      valid: typeof v?.valid === 'boolean' ? v.valid : (fieldResults[k] ?? true),
    };
  });

  const qr = raw?.detection?.qr_code || raw?.detection?.qr_crosscheck || {};
  const stamps = raw?.detection?.stamps || [];
  const signatures = raw?.detection?.signatures || [];
  const visual = raw?.tamper?.visual_authenticity || {};
  const blur = visual?.blur || {};
  const ela = visual?.ela || {};
  const holo = visual?.hologram || {};
  const moire = visual?.moire || {};
  const overallAuthentic = Boolean(visual?.overall_authentic);

  return {
    doc_id: String(raw?.doc_id || raw?.id || ''),
    document_type: String(raw?.document_type || raw?.template_id || raw?.doc_type || 'unknown'),
    status: (raw?.status === 'success' ? 'pending' : (raw?.status || 'pending')) as VerificationResult['status'],
    fields,
    ocr_confidence: toPercent(raw?.ocr_confidence ?? raw?.confidence_scores?.ocr ?? 0),
    validation: {
      valid: Boolean(validation?.valid ?? validation?.overall_valid),
      field_results: fieldResults,
      errors: Array.isArray(validation?.errors) ? validation.errors : (Array.isArray(validation?.flags) ? validation.flags : []),
    },
    detection: {
      stamp_detected: Boolean(raw?.detection?.stamp_detected),
      stamp_location: stamps?.[0]?.bbox
        ? { x: stamps[0].bbox[0], y: stamps[0].bbox[1], width: stamps[0].bbox[2], height: stamps[0].bbox[3] }
        : undefined,
      signature_detected: Boolean(raw?.detection?.signature_detected),
      signature_location: signatures?.[0]?.bbox
        ? {
            x: signatures[0].bbox[0],
            y: signatures[0].bbox[1],
            width: signatures[0].bbox[2],
            height: signatures[0].bbox[3],
          }
        : undefined,
      qr_code: {
        present: Boolean(qr?.present ?? qr?.qr_found),
        data: qr?.qr_data || '',
        status: mapQrStatus(qr?.status || qr?.authenticity_verdict),
      },
    },
    authenticity: {
      blur_check: { score: Number(blur?.blur_score || 0), is_blurry: Boolean(blur?.is_blurry) },
      ela_check: {
        score: Number(ela?.ela_mean_diff || 0),
        tampering_detected: Boolean(ela?.tampering_suspected),
      },
      hologram_check: {
        consistent: Boolean(holo?.reflection_detected),
        confidence: Number(holo?.bright_pixel_ratio || 0),
      },
      moire_check: { detected: Boolean(moire?.moire_detected), confidence: Number(moire?.frequency_ratio || 0) },
      overall: overallAuthentic ? 'AUTHENTIC' : raw?.tamper?.is_suspicious ? 'LIKELY_FAKE' : 'SUSPICIOUS',
    },
    tamper: {
      is_suspicious: Boolean(raw?.tamper?.is_suspicious),
      is_duplicate: Boolean(raw?.tamper?.is_duplicate),
      exif_anomaly: Boolean(raw?.tamper?.exif_anomaly),
      flags: Array.isArray(raw?.tamper?.flags) ? raw.tamper.flags : [],
    },
    reasoning: {
      classification_reason: String(raw?.reasoning?.classification || ''),
      validation_explanation: String(raw?.reasoning?.validation || ''),
      ai_verdict: String(raw?.reasoning?.ai_verdict || raw?.reasoning?.llm_verdict?.verdict || ''),
      recommendation: (raw?.reasoning?.recommendation || 'REVIEW') as ReasoningResult['recommendation'],
      recommendation_reason: String(raw?.reasoning?.recommendation_reason || ''),
    },
    signature: raw?.signature ? {
      detected: Boolean(raw.signature.detected),
      confidence: Number(raw.signature.confidence || 0),
      zone: String(raw.signature.zone || ''),
      color_type: String(raw.signature.color_type || ''),
      coordinates: raw.signature.coordinates,
      cropped_image: String(raw.signature.cropped_image || ''),
      quality_score: Number(raw.signature.quality_score || 0),
      ink_coverage: Number(raw.signature.ink_coverage || 0),
      stroke_count: Number(raw.signature.stroke_count || 0),
      message: String(raw.signature.message || ''),
      debug: String(raw.signature.debug || ''),
    } : undefined,
    raw_response: raw?.raw_response || raw,
  };
}

class ApiService {
  private client: AxiosInstance;
  private baseUrl: string;

  constructor() {
    this.baseUrl = import.meta.env.VITE_API_BASE_URL || localStorage.getItem('apiBaseUrl') || 'http://localhost:8000';
    this.client = axios.create({
      baseURL: this.baseUrl,
      timeout: 300000,  // 5 min — OCR on CPU can take 30-90s
      headers: {
        'Accept': 'application/json',
      },
    });

    // Request interceptor
    this.client.interceptors.request.use(
      (config) => {
        console.log(`API Request: ${config.method?.toUpperCase()} ${config.url}`);
        return config;
      },
      (error) => Promise.reject(error)
    );

    // Response interceptor
    this.client.interceptors.response.use(
      (response) => response,
      (error: AxiosError) => {
        console.error('API Error:', error.message);
        return Promise.reject(error);
      }
    );
  }

  updateBaseUrl(url: string) {
    this.baseUrl = url;
    this.client.defaults.baseURL = url;
    localStorage.setItem('apiBaseUrl', url);
  }

  getBaseUrl(): string {
    return this.baseUrl;
  }

  // Verify document
  async verifyDocument(file: File, operatorId: string): Promise<VerificationResult> {
    const formData = new FormData()
    formData.append('file', file)
    formData.append('operator_id', operatorId)
    
    try {
      const response = await fetch('http://localhost:8000/v1/verify', {
        method: 'POST',
        body: formData,
        signal: AbortSignal.timeout(300000),  // 5 min — OCR on CPU can take 30-90s
      })
      
      if (!response.ok) {
        const errorText = await response.text()
        throw new Error(`Server error ${response.status}: ${errorText}`)
      }
      
      const data = await response.json()
      return normalizeVerificationResult(data)
    } catch (error) {
      if (error instanceof Error) {
        throw new Error(`Upload failed: ${error.message}`)
      }
      throw error
    }
  }

  // Get queue
  async getQueue(): Promise<QueueItem[]> {
    const response = await this.client.get('/v1/queue');
    const docs = Array.isArray(response.data) ? response.data : response.data?.documents || [];
    return docs.map((d: any) => ({
      doc_id: String(d?.id || d?.doc_id || ''),
      document_type: String(d?.template_id || d?.doc_type || 'unknown'),
      status: String(d?.status || 'pending'),
      ocr_confidence: Number(d?.confidence_scores?.ocr || 0),
      qr_authentic: Boolean(d?.raw_ocr?.detection?.qr_crosscheck?.authenticity_verdict === 'AUTHENTIC'),
      blur_status: 'sharp',
      stamp_detected: Boolean(d?.stamp_detected),
      created_at: String(d?.created_at || new Date().toISOString()),
    }));
  }

  // Get document details
  async getDocument(docId: string): Promise<VerificationResult> {
    const response = await this.client.get(`/v1/documents/${docId}`);
    return normalizeVerificationResult(response.data?.document || response.data);
  }

  // Submit correction/decision
  async submitCorrection(
    docId: string,
    decision: 'approved' | 'review' | 'rejected',
    corrections?: Record<string, string>
  ): Promise<void> {
    await this.client.post('/v1/correct', {
      doc_id: docId,
      decision,
      corrections,
    });
  }

  // Export document
  getExportUrl(docId: string, format: 'csv' | 'json' = 'csv'): string {
    return `${this.baseUrl}/v1/export/${docId}${format === 'json' ? '?format=json' : ''}`;
  }

  // Download export
  async downloadExport(docId: string, format: 'csv' | 'json' = 'csv'): Promise<void> {
    const url = this.getExportUrl(docId, format);
    try {
      const response = await this.client.get(`/v1/export/${docId}`, {
        params: format === 'json' ? { format: 'json' } : undefined,
        responseType: 'blob',
      });
      const blob = new Blob([response.data], {
        type: format === 'csv' ? 'text/csv' : 'application/json',
      });
      const downloadUrl = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = downloadUrl;
      link.download = `document_${docId}.${format}`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      window.URL.revokeObjectURL(downloadUrl);
    } catch {
      // Fallback to direct open if XHR blob download fails.
      window.open(url, '_blank', 'noopener,noreferrer');
    }
  }

  // Get wallet (approved documents)
  async getWallet(): Promise<any[]> {
    const response = await this.client.get('/v1/wallet');
    return response.data?.wallet || [];
  }

  // Translate document fields to English
  async translateDocument(docId: string): Promise<{
    detected_language: string;
    language_code: string;
    is_multilingual: boolean;
    original_fields: Record<string, { value: string; confidence: number }>;
    translated_fields: Record<string, string>;
    translated_text: string;
    script_fraction: number;
    error?: string;
  }> {
    const response = await this.client.post('/v1/translate', { doc_id: docId });
    return response.data;
  }

  // Get health status
  async getHealth(): Promise<HealthStatus> {
    const response = await this.client.get('/v1/health');
    return response.data;
  }

  // Get offline status
  async getOfflineStatus(): Promise<OfflineStatus> {
    const response = await this.client.get('/v1/offline/status');
    const d = response.data || {};
    return {
      online: Boolean(d.online ?? d.is_online),
      pending_sync: Number(d.pending_sync ?? d.pending_offline_jobs ?? 0),
      last_sync: d.last_sync,
    };
  }

  // Trigger sync
  async syncNow(): Promise<SyncResult> {
    const response = await this.client.post('/v1/sync');
    return response.data;
  }

  // Check if API is reachable
  async isReachable(): Promise<boolean> {
    try {
      await this.client.get('/v1/health', { timeout: 5000 });
      return true;
    } catch {
      return false;
    }
  }
}

export const apiService = new ApiService();
