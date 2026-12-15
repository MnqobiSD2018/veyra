/**
 * Payment boundary.
 *
 * Nothing here talks to a payment provider and no money moves. To go live, implement
 * `PaymentGateway` against your backend (which should hold all provider credentials)
 * and export it as `gateway`. The checkout page will not need to change.
 */
export interface PaymentRequest { methodId: string; amount: number; currency: 'USD'; reference: string }
export interface PaymentResult { status: 'simulated' | 'paid' | 'failed'; message?: string }
export interface PaymentGateway { pay: (request: PaymentRequest) => Promise<PaymentResult> }

const simulatedGateway: PaymentGateway = {
  pay: () => new Promise((resolve) => setTimeout(() => resolve({ status: 'simulated' }), 1400)),
};

export const gateway: PaymentGateway = simulatedGateway;
