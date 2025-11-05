import { IPlan } from '@/override/types/plan';

export interface IPriceDetail {
  price: string;
  stripePriceId: string;
}
export interface IDisease {
  id: string;
  name: string;
  description: string;
  category: string;
  plans: IPlan[];
}

export interface IAdminDisease {
  id: string;
  name: string;
  description: string;
  category: string;
  isVisible: boolean;
  systemPrompt: string;
  plans: IPlan[];
}

export interface ICheckoutRequest {
  price_id: string;
  customer_email: string;
  disease_id: string;
  timestamp?: number;
}

export interface ICheckoutResponse {
  url: string;
}
