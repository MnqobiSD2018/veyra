/** Checkout configuration for Zimbabwe. The checkout UI reads everything from this file. */
export interface DeliveryMethod { id: string; name: string; detail: string; fee: number; days: [number, number]; cities?: string[]; freeEligible?: boolean }
export interface PaymentMethod { id: string; name: string; detail: string }

export const FREE_DELIVERY_FROM = 150;

export const cities = ['Harare', 'Bulawayo', 'Chitungwiza', 'Mutare', 'Gweru', 'Kwekwe', 'Kadoma', 'Masvingo', 'Chinhoyi', 'Marondera', 'Bindura', 'Victoria Falls', 'Kariba', 'Hwange', 'Beitbridge'];

export const deliveryMethods: DeliveryMethod[] = [
  { id: 'standard', name: 'Nationwide courier', detail: '2 to 4 working days, anywhere in Zimbabwe', fee: 8, days: [2, 4], freeEligible: true },
  { id: 'express', name: 'Harare next day', detail: 'Order before 2 pm, Harare and Chitungwiza only', fee: 5, days: [1, 1], cities: ['Harare', 'Chitungwiza'] },
  { id: 'collect', name: 'Collection point', detail: 'We message you when it is ready to collect', fee: 0, days: [2, 3] },
];

/** Placeholders only: none of these is connected to a provider. See services/payments.ts. */
export const paymentMethods: PaymentMethod[] = [
  { id: 'ecocash', name: 'EcoCash', detail: 'Mobile money, USD wallet' },
  { id: 'onemoney', name: 'OneMoney', detail: 'Mobile money' },
  { id: 'innbucks', name: 'InnBucks', detail: 'Pay from your InnBucks wallet' },
  { id: 'card', name: 'Visa, Mastercard or ZimSwitch', detail: 'Debit or credit card' },
  { id: 'cod', name: 'Cash on delivery', detail: 'Pay the courier in USD' },
];
