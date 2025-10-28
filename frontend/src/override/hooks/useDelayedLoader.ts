import { useState, useEffect } from "react";


export function useDelayedLoader(
  isDataLoaded: boolean,
  minDelay: number = 2500
) {
  const [showLoader, setShowLoader] = useState(true);

  useEffect(() => {
    if (!isDataLoaded) return;

    const timer = setTimeout(() => {
      setShowLoader(false);
    }, minDelay);

    return () => clearTimeout(timer);
  }, [isDataLoaded, minDelay]);

  return showLoader;
}
