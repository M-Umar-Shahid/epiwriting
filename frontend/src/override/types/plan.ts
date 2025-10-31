
import { Currency, Interval } from "@/override/types/enums";

export interface IPlan {
  interval: Interval;
  intervalCount: number;
  price: {
    [key in Currency]: {
      price: string;
      stripePriceId: string;
    };
  };
}

export interface ISubscription {
  diseaseId: string;
  diseaseName: string;
  status:
    | 'active'
    | 'canceled'
    | 'past_due'
    | 'incomplete'
    | 'incomplete_expired'
    | 'trialing'
    | 'unpaid'
    | 'renewing_soon'
    | 'cancelled_active'; 
  currentPeriodStart: string; 
  currentPeriodEnd: string; 
  cancelAtPeriodEnd: boolean;
}
