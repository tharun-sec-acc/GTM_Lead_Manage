"use client";

import React, { useEffect, useState } from "react";
import { getAnalytics } from "../lib/analytics";

interface ConsentBannerProps {
  onConsentChange?: (enabled: boolean, replay: boolean) => void;
}

export default function ConsentBanner({ onConsentChange }: ConsentBannerProps) {
  const [showBanner, setShowBanner] = useState(false);
  const [preferences, setPreferences] = useState<{ analytics_enabled: boolean; replay_enabled: boolean } | null>(null);

  useEffect(() => {
    const analytics = getAnalytics();
    const prefs = analytics.getPreferences();
    
    if (!prefs || !prefs.analytics_enabled) {
      setShowBanner(true);
    } else {
      setPreferences(prefs);
    }
  }, []);

  const handleAccept = (replay: boolean = false) => {
    const analytics = getAnalytics();
    analytics.setPreferences(true, replay);
    setPreferences({ analytics_enabled: true, replay_enabled: replay });
    setShowBanner(false);
    onConsentChange?.(true, replay);
  };

  const handleDecline = () => {
    const analytics = getAnalytics();
    analytics.setPreferences(false, false);
    setPreferences({ analytics_enabled: false, replay_enabled: false });
    setShowBanner(false);
    onConsentChange?.(false, false);
  };

  if (!showBanner) return null;

  return (
    <div className="fixed bottom-0 left-0 right-0 z-50 bg-white border-t border-gray-200 shadow-lg">
      <div className="max-w-7xl mx-auto px-4 py-4">
        <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
          <div className="flex-1">
            <h3 className="text-lg font-semibold text-gray-900 mb-1">
              We value your privacy
            </h3>
            <p className="text-sm text-gray-600">
              We use analytics to understand how you use InsightPilots and improve your experience. 
              We never collect passwords, keystrokes, or sensitive customer data. 
              You can opt out at any time in Settings.
            </p>
          </div>
          <div className="flex flex-col sm:flex-row gap-2">
            <button
              onClick={() => handleAccept(false)}
              className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors text-sm font-medium"
            >
              Accept
            </button>
            <button
              onClick={handleDecline}
              className="px-4 py-2 bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200 transition-colors text-sm font-medium"
            >
              Decline
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
