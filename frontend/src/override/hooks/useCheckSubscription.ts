import { useEffect, useState } from "react";
import api from "../api/apiClient";
import { ISubscription } from "../types/plan";
import { STRIPE_USER_SUBSCRIPTIONS } from "../lib/constants";

export function useCheckSubscription(userEmail?: string) {
  const [hasSubscription, setHasSubscription] = useState<boolean | null>(null);

  useEffect(() => {
    if (!userEmail) return;

    const fetchSubscriptions = async () => {
      try {
        const subscriptions = await api.get<ISubscription[]>(
          `${STRIPE_USER_SUBSCRIPTIONS}?email=${encodeURIComponent(userEmail)}`
        );

        setHasSubscription(subscriptions.length > 0);
      } catch (error) {
        console.error("Error checking subscription:", error);
        setHasSubscription(false);
      }
    };

    fetchSubscriptions();
  }, [userEmail]);

  return hasSubscription;
}
