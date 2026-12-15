"use client";

import { useEffect } from "react";
import { usePathname } from "next/navigation";
import { getAnalytics } from "../lib/analytics";

/**
 * AnalyticsTracker component that initializes tracking and handles page views.
 * Should be placed in the root layout to track all page navigations.
 */
export default function AnalyticsTracker() {
  const pathname = usePathname();

  useEffect(() => {
    const analytics = getAnalytics();
    
    // Start auto-batching on mount
    analytics.startAutoBatch();

    // Track page view on pathname change
    analytics.trackPageView();

    // Track active time periodically
    const activeTimeInterval = setInterval(() => {
      analytics.updateActiveTime();
    }, 10000); // Every 10 seconds

    return () => {
      clearInterval(activeTimeInterval);
      analytics.stopAutoBatch();
      analytics.flush(); // Flush remaining events on unmount
    };
  }, [pathname]);

  return null;
}
