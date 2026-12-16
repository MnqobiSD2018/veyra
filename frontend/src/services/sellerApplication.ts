import { api } from './api';
import type { SellerStatus } from '@/types';

/* Applying to sell on VEYRA. A person becomes a seller only once VEYRA approves them. */

export type BusinessType = 'individual' | 'registered';
export type DocumentKind = 'national_id' | 'business_registration' | 'tax_clearance' | 'proof_of_address' | 'other';

export interface SellerDocument { id: number; kind: DocumentKind; kindLabel: string; originalName: string; contentType: string; size: number; uploadedAt: string }

export interface ApplicationDetails {
  storeName: string; description: string; phone: string; businessType: BusinessType; businessName: string;
  registrationNumber: string; taxNumber: string; city: string; address: string;
}

export interface Application extends ApplicationDetails {
  status: SellerStatus; statusLabel: string; slug: string; submittedAt: string | null; approvedAt: string | null; decisionNote: string;
  documents: SellerDocument[]; requiredDocuments: DocumentKind[]; missing: string[]; editable: boolean;
}

export const DOCUMENT_LABELS: Record<DocumentKind, string> = {
  national_id: 'National ID or passport',
  business_registration: 'Certificate of incorporation or business registration',
  tax_clearance: 'Tax clearance (ITF263)',
  proof_of_address: 'Proof of address',
  other: 'Other supporting document',
};

export const applicationApi = {
  /** Null until they start an application. */
  get: () => api.get<Application | null>('seller-application/').then((a) => a || null),
  save: (details: ApplicationDetails) => api.put<Application>('seller-application/', details),
  upload: (kind: DocumentKind, file: File) => {
    const body = new FormData();
    body.append('kind', kind);
    body.append('file', file);
    return api.post<Application>('seller-application/documents/', body);
  },
  remove: (id: number) => api.delete<Application>(`seller-application/documents/${id}/`),
  submit: () => api.post<Application>('seller-application/submit/'),
  fileUrl: (id: number) => `/api/v1/seller-application/documents/${id}/file/`,
};
