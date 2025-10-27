import { useState, useEffect } from "react";
import { Currency } from "@/override/types/enums";

interface UserLocation {
  country: string | null;
  currency: "usd" | "brl";
  loading: boolean;
  error: string | null;
}

export function useUserLocationCurrency(): UserLocation {
  const [country, setCountry] = useState<string | null>(null);
  const [currency, setCurrency] = useState<Currency>(Currency.USD);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const detectLocation = async () => {
      try {
        // ✅ Use multiple reliable free APIs with fallbacks
        const apis = [
          {
            url: "https://api.ip.sb/geoip",
            mapper: (data: any) => data.country_code
          },
          {
            url: "https://ipwhois.app/json/", 
            mapper: (data: any) => data.country_code
          },
          {
            url: "https://ipapi.co/json/",
            mapper: (data: any) => data.country
          }
        ];

        let detectedCountry = "US"; // Default

        for (const api of apis) {
          try {
            const controller = new AbortController();
            const timeoutId = setTimeout(() => controller.abort(), 3000);
            
            const response = await fetch(api.url, {
              signal: controller.signal,
              headers: { 'Accept': 'application/json' }
            });
            
            clearTimeout(timeoutId);
            
            if (response.ok) {
              const data = await response.json();
              detectedCountry = api.mapper(data) || "US";
              break; // Success, exit loop
            }
          } catch {
            continue; // Try next API
          }
        }

        setCountry(detectedCountry);
        
        // Set currency
        if (["BR", "BRA"].includes(detectedCountry)) {
          setCurrency(Currency.BRL);
        } else {
          setCurrency(Currency.USD);
        }

      } catch (err: any) {
        console.error("Location detection failed:", err);
        
        // Final fallback - use browser hints
        const lang = navigator.language.toLowerCase();
        const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone;
        
        if (lang.includes("pt-br") || timezone.includes("Brazil")) {
          setCurrency(Currency.BRL);
          setCountry("BR");
        } else {
          setCurrency(Currency.USD);
          setCountry("US");
        }
        
        setError("Used fallback detection");
      } finally {
        setLoading(false);
      }
    };

    detectLocation();
  }, []);

  return { country, currency, loading, error };
}