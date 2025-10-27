export interface IPriceDetail {
    price: string;
    stripePriceId: string;
  }
  
  export interface Plan {
    interval: string;
    intervalCount: number;
    price: {
      usd: IPriceDetail;
      brl: IPriceDetail;
    };
  }
  
  export interface IDisease {
    id: string;
    name: string;
    description: string;
    category: string;
    plans: Plan[];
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