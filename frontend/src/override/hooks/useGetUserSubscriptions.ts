import { useEffect, useState } from "react";
import api from "../api/apiClient";
import { ISubscription } from "../types/plan";
import { STRIPE_USER_SUBSCRIPTIONS } from "../lib/constants";

export function useGetUserSubscriptions(userEmail?: string) {
  const [subscriptions, setSubscriptions] = useState<ISubscription[] | null>(
    null
  );

  useEffect(() => {
    if (!userEmail) return;

    const fetchSubscriptions = async () => {
      try {
        const data = await api.get<ISubscription[]>(
          `${STRIPE_USER_SUBSCRIPTIONS}?email=${encodeURIComponent(userEmail)}`
        );
        setSubscriptions(data);
      } catch (error) {
        console.error("Error fetching subscriptions:", error);
        setSubscriptions([]);
      }
    };

    fetchSubscriptions();
  }, [userEmail]);

  return subscriptions;
}
