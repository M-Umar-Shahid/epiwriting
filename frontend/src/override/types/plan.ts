
export interface IPlan {
  interval: string;
  intervalCount: number;
  price: {
    usd: {
      price: string;
      stripePriceId: string;
    };
    brl: {
      price: string;
      stripePriceId: string;
    };
  };
}

export interface ISubscription {
    diseaseId: string;
    status: 'active' | 'canceled' | 'past_due' | 'incomplete' | 'incomplete_expired' | 'trialing' | 'unpaid';
  }