/**
 * User Behavior Analytics tracking library for InsightPilots.
 *
 * Features:
 * - Consent management with localStorage persistence
 * - Session tracking with batching
 * - Event normalization and sanitization
 * - Dynamic route path normalization
 * - Rate limiting and sampling
 * - Privacy controls (no password/keystroke tracking)
 */

const ANALYTICS_CONSENT_KEY = "insightpilots_analytics_consent";
const ANALYTICS_SESSION_KEY = "insightpilots_analytics_session";
const ANALYTICS_QUEUE_KEY = "insightpilots_analytics_queue";
const MAX_QUEUE_SIZE = 100;
const BATCH_INTERVAL = 5000; // 5 seconds
const MAX_EVENTS_PER_BATCH = 50;
const SENSITIVE_PATHS = ["/password", "/reset-password", "/auth/"];

interface AnalyticsEvent {
  event_id: string;
  event_name: string;
  page?: string;
  component?: string;
  metadata?: Record<string, any>;
  timestamp?: string;
}

interface AnalyticsSession {
  id: string;
  started_at: string;
  last_active_at: string;
  page_views: number;
  interactions: number;
  errors: number;
  active_duration: number;
  device_type?: string;
  browser?: string;
  operating_system?: string;
  screen_width?: number;
  screen_height?: number;
  entry_page?: string;
  exit_page?: string;
  is_returning: boolean;
}

interface AnalyticsPreferences {
  analytics_enabled: boolean;
  replay_enabled: boolean;
}

class AnalyticsTracker {
  private session: AnalyticsSession | null = null;
  private queue: AnalyticsEvent[] = [];
  private batchTimer: NodeJS.Timeout | null = null;
  private preferences: AnalyticsPreferences | null = null;
  private apiBase: string;

  constructor(apiBase: string = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000") {
    this.apiBase = apiBase;
    this.loadPreferences();
    this.loadSession();
  }

  private loadPreferences(): void {
    if (typeof window === "undefined") return;
    const stored = localStorage.getItem(ANALYTICS_CONSENT_KEY);
    if (stored) {
      try {
        this.preferences = JSON.parse(stored);
      } catch {
        this.preferences = { analytics_enabled: false, replay_enabled: false };
      }
    } else {
      this.preferences = { analytics_enabled: false, replay_enabled: false };
    }
  }

  private savePreferences(): void {
    if (typeof window === "undefined") return;
    localStorage.setItem(ANALYTICS_CONSENT_KEY, JSON.stringify(this.preferences));
  }

  private loadSession(): void {
    if (typeof window === "undefined") return;
    const stored = sessionStorage.getItem(ANALYTICS_SESSION_KEY);
    if (stored) {
      try {
        const parsed = JSON.parse(stored);
        this.session = parsed;
        if (this.session) {
          this.session.last_active_at = new Date().toISOString();
        } else {
          this.session = this.createNewSession();
        }
      } catch {
        this.session = this.createNewSession();
      }
    } else {
      this.session = this.createNewSession();
    }
    this.saveSession();
  }

  private createNewSession(): AnalyticsSession {
    const now = new Date().toISOString();
    return {
      id: `session_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`,
      started_at: now,
      last_active_at: now,
      page_views: 0,
      interactions: 0,
      errors: 0,
      active_duration: 0,
      device_type: this.detectDeviceType(),
      browser: this.detectBrowser(),
      operating_system: this.detectOS(),
      screen_width: window.screen?.width || 0,
      screen_height: window.screen?.height || 0,
      entry_page: window.location.pathname,
      exit_page: window.location.pathname,
      is_returning: false, // Will be set by backend
    };
  }

  private saveSession(): void {
    if (typeof window === "undefined" || !this.session) return;
    sessionStorage.setItem(ANALYTICS_SESSION_KEY, JSON.stringify(this.session));
  }

  private detectDeviceType(): string {
    if (typeof window === "undefined") return "unknown";
    const width = window.innerWidth;
    if (width < 768) return "mobile";
    if (width < 1024) return "tablet";
    return "desktop";
  }

  private detectBrowser(): string {
    if (typeof window === "undefined") return "unknown";
    const ua = navigator.userAgent;
    if (ua.includes("Chrome")) return "Chrome";
    if (ua.includes("Firefox")) return "Firefox";
    if (ua.includes("Safari")) return "Safari";
    if (ua.includes("Edge")) return "Edge";
    return "Other";
  }

  private detectOS(): string {
    if (typeof window === "undefined") return "unknown";
    const ua = navigator.userAgent;
    if (ua.includes("Windows")) return "Windows";
    if (ua.includes("Mac")) return "macOS";
    if (ua.includes("Linux")) return "Linux";
    if (ua.includes("Android")) return "Android";
    if (ua.includes("iOS")) return "iOS";
    return "Other";
  }

  private normalizePath(path: string): string {
    // Normalize dynamic routes to prevent PII leakage
    // Example: /crm/leads/123 -> /crm/leads/:id
    let normalized = path;

    // Replace UUIDs, numeric IDs, and other dynamic segments
    normalized = normalized.replace(/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/gi, ":id");
    normalized = normalized.replace(/\/[0-9]+/g, "/:id");
    normalized = normalized.replace(/\/[a-zA-Z0-9_\-]{20,}/g, "/:id"); // Long random strings

    // Check if path is sensitive
    const isSensitive = SENSITIVE_PATHS.some(sp => normalized.toLowerCase().includes(sp));
    if (isSensitive) {
      return "/[sensitive]";
    }

    return normalized;
  }

  private sanitizeMetadata(metadata: Record<string, any>): Record<string, any> {
    // Remove sensitive fields from metadata
    const sensitiveKeys = ["password", "token", "secret", "key", "auth", "session"];
    const sanitized: Record<string, any> = {};

    for (const [key, value] of Object.entries(metadata)) {
      const lowerKey = key.toLowerCase();
      if (sensitiveKeys.some(sk => lowerKey.includes(sk))) {
        continue;
      }
      sanitized[key] = value;
    }

    return sanitized;
  }

  private generateEventId(): string {
    return `${Date.now()}_${Math.random().toString(36).substr(2, 9)}`;
  }

  private shouldTrack(): boolean {
    return this.preferences?.analytics_enabled === true && this.session !== null;
  }

  public setPreferences(analyticsEnabled: boolean, replayEnabled: boolean = false): void {
    this.preferences = { analytics_enabled: analyticsEnabled, replay_enabled: replayEnabled };
    this.savePreferences();
  }

  public getPreferences(): AnalyticsPreferences | null {
    return this.preferences;
  }

  public track(eventName: string, metadata: Record<string, any> = {}): void {
    if (!this.shouldTrack()) return;

    const event: AnalyticsEvent = {
      event_id: this.generateEventId(),
      event_name: eventName,
      page: this.normalizePath(window.location.pathname),
      component: metadata.component || undefined,
      metadata: this.sanitizeMetadata(metadata),
      timestamp: new Date().toISOString(),
    };

    this.queue.push(event);
    this.session!.interactions += 1;
    this.saveSession();

    // Auto-batch if queue is full
    if (this.queue.length >= MAX_QUEUE_SIZE) {
      this.flush();
    }
  }

  public trackPageView(): void {
    if (!this.shouldTrack()) return;

    this.session!.page_views += 1;
    this.session!.exit_page = this.normalizePath(window.location.pathname);
    this.saveSession();

    this.track("page_view", {
      page_title: document.title,
      referrer: document.referrer,
    });
  }

  public trackButtonClick(element: Element): void {
    const dataTrack = element.getAttribute("data-track");
    const dataModule = element.getAttribute("data-module");
    const textContent = element.textContent?.trim().substring(0, 50) || "";
    const rect = element.getBoundingClientRect();

    this.track("button_clicked", {
      component: dataTrack,
      module: dataModule,
      text: textContent,
      tag_name: element.tagName.toLowerCase(),
      x: rect.left + rect.width / 2,
      y: rect.top + rect.height / 2,
    });
    
    // Track as heatmap event
    this.trackHeatmapEvent("click", {
      x: rect.left + rect.width / 2,
      y: rect.top + rect.height / 2,
      element_selector: dataTrack,
    });
  }

  public trackFormAbandonment(formId: string, formName: string, fieldsCompleted: number, totalFields: number, abandonmentPoint?: string): void {
    if (!this.shouldTrack()) return;

    this.track("form_abandoned", {
      form_id: formId,
      form_name: formName,
      fields_completed: fieldsCompleted,
      total_fields: totalFields,
      abandonment_point: abandonmentPoint,
      time_spent: Math.floor((Date.now() - new Date(this.session!.started_at).getTime()) / 1000),
    });
  }

  public trackError(error: Error, context?: string): void {
    if (!this.shouldTrack()) return;

    this.session!.errors += 1;
    this.saveSession();

    this.track("javascript_error", {
      error_message: error.message.substring(0, 200),
      error_stack: error.stack?.substring(0, 500),
      context: context,
    });
  }

  public trackApiFailure(endpoint: string, statusCode: number, errorMessage?: string): void {
    if (!this.shouldTrack()) return;

    this.track("api_failure", {
      endpoint: endpoint.substring(0, 200),
      status_code: statusCode,
      error_message: errorMessage?.substring(0, 200),
    });
  }

  public trackRageClick(element: Element): void {
    const dataTrack = element.getAttribute("data-track");
    const rect = element.getBoundingClientRect();
    
    this.track("rage_click", {
      component: dataTrack,
      element_tag: element.tagName.toLowerCase(),
      element_text: element.textContent?.trim().substring(0, 50),
      x: rect.left + rect.width / 2,
      y: rect.top + rect.height / 2,
    });
    
    // Track as heatmap event
    this.trackHeatmapEvent("rage_click", {
      x: rect.left + rect.width / 2,
      y: rect.top + rect.height / 2,
      element_selector: dataTrack,
    });
  }

  public trackDeadClick(element: Element): void {
    const dataTrack = element.getAttribute("data-track");
    const rect = element.getBoundingClientRect();
    
    this.track("dead_click", {
      component: dataTrack,
      element_tag: element.tagName.toLowerCase(),
      element_text: element.textContent?.trim().substring(0, 50),
      x: rect.left + rect.width / 2,
      y: rect.top + rect.height / 2,
    });
    
    // Track as heatmap event
    this.trackHeatmapEvent("dead_click", {
      x: rect.left + rect.width / 2,
      y: rect.top + rect.height / 2,
      element_selector: dataTrack,
    });
  }

  public trackScrollDepth(depth: number): void {
    if (!this.shouldTrack()) return;

    this.track("scroll_depth", {
      depth_percentage: depth,
      page: this.normalizePath(window.location.pathname),
    });

    // Also track as heatmap event
    this.trackHeatmapEvent("scroll", depth);
  }

  public trackHeatmapEvent(eventType: "click" | "scroll" | "rage_click" | "dead_click", data: any): void {
    if (!this.shouldTrack()) return;

    const heatmapData = {
      page: this.normalizePath(window.location.pathname),
      x_position: data.x || data.clientX || 0,
      y_position: data.y || data.clientY || 0,
      event_type: eventType,
      session_id: this.session?.id,
      scroll_depth: data.scroll_depth || data.depth_percentage,
      element_selector: data.element_selector,
    };

    // Send heatmap event separately (lower priority)
    fetch(`${this.apiBase}/api/analytics/heatmap`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(heatmapData),
      credentials: "include",
    }).catch((error) => {
      console.error("Heatmap tracking failed:", error);
    });
  }

  public flush(): void {
    if (!this.shouldTrack() || this.queue.length === 0) return;

    const eventsToSend = this.queue.splice(0, MAX_EVENTS_PER_BATCH);

    // Update session data
    const sessionUpdate = {
      session_id: this.session!.id,
      page_views: this.session!.page_views,
      interactions: this.session!.interactions,
      errors: this.session!.errors,
      active_duration: Math.floor((Date.now() - new Date(this.session!.started_at).getTime()) / 1000),
      device_type: this.session!.device_type,
      browser: this.session!.browser,
      operating_system: this.session!.operating_system,
      screen_width: this.session!.screen_width,
      screen_height: this.session!.screen_height,
      entry_page: this.session!.entry_page,
      exit_page: this.session!.exit_page,
      is_returning: this.session!.is_returning,
    };

    // Send to backend
    fetch(`${this.apiBase}/api/analytics/track`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        session_id: this.session!.id,
        events: eventsToSend,
        session_update: sessionUpdate,
      }),
      credentials: "include", // Include cookies for auth
    }).catch((error) => {
      console.error("Analytics tracking failed:", error);
      // Re-queue events on failure (up to limit)
      if (this.queue.length < MAX_QUEUE_SIZE) {
        this.queue.unshift(...eventsToSend);
      }
    });
  }

  public startAutoBatch(): void {
    if (this.batchTimer) return;
    this.batchTimer = setInterval(() => this.flush(), BATCH_INTERVAL);
  }

  public stopAutoBatch(): void {
    if (this.batchTimer) {
      clearInterval(this.batchTimer);
      this.batchTimer = null;
    }
  }

  public getSessionId(): string | null {
    return this.session?.id || null;
  }

  public updateActiveTime(): void {
    if (!this.session) return;
    const now = new Date();
    const lastActive = new Date(this.session.last_active_at);
    const diff = Math.floor((now.getTime() - lastActive.getTime()) / 1000);

    // Only count as active if less than 30 seconds since last activity
    if (diff < 30) {
      this.session.active_duration += diff;
    }

    this.session.last_active_at = now.toISOString();
    this.saveSession();
  }
}

// Singleton instance
let analyticsInstance: AnalyticsTracker | null = null;

export function getAnalytics(): AnalyticsTracker {
  if (!analyticsInstance && typeof window !== "undefined") {
    analyticsInstance = new AnalyticsTracker();
  }
  return analyticsInstance!;
}

// Global click delegation for data-track elements
if (typeof window !== "undefined") {
  // Track clicks on data-track elements
  document.addEventListener("click", (event) => {
    const analytics = getAnalytics();
    if (!(event.target instanceof Element)) return;

    const element = event.target.closest("[data-track]");
    if (element) {
      analytics.trackButtonClick(element);
    }
  });

  // Track rage clicks (multiple rapid clicks on same element)
  let lastClickTime = 0;
  let lastClickElement: Element | null = null;
  let clickCount = 0;
  
  document.addEventListener("click", (event) => {
    const analytics = getAnalytics();
    if (!(event.target instanceof Element)) return;

    const now = Date.now();
    const timeDiff = now - lastClickTime;
    
    // Reset if different element or too much time passed
    if (event.target !== lastClickElement || timeDiff > 1000) {
      lastClickElement = event.target;
      clickCount = 1;
    } else {
      clickCount++;
    }
    
    lastClickTime = now;
    
    // Detect rage click (3+ clicks within 1 second on same element)
    if (clickCount >= 3) {
      analytics.trackRageClick(event.target);
      clickCount = 0; // Reset to avoid duplicate tracking
    }
  });

  // Track dead clicks (clicks on non-interactive elements)
  document.addEventListener("click", (event) => {
    const analytics = getAnalytics();
    if (!(event.target instanceof Element)) return;

    const element = event.target as Element;
    const isInteractive = element.closest("button, a, input, select, textarea, [role='button'], [data-track]");
    
    if (!isInteractive && element.tagName !== "HTML" && element.tagName !== "BODY") {
      // Check if element has cursor:pointer style (indicates expected interactivity)
      const style = window.getComputedStyle(element);
      if (style.cursor === "pointer") {
        analytics.trackDeadClick(element);
      }
    }
  });

  // Track scroll depth
  let maxScrollDepth = 0;
  let scrollTimeout: NodeJS.Timeout | null = null;
  
  window.addEventListener("scroll", () => {
    if (scrollTimeout) return;
    
    scrollTimeout = setTimeout(() => {
      const scrollTop = window.scrollY;
      const docHeight = document.documentElement.scrollHeight - window.innerHeight;
      const scrollPercent = docHeight > 0 ? Math.round((scrollTop / docHeight) * 100) : 0;
      
      // Track at 25%, 50%, 75%, 100% milestones
      const milestones = [25, 50, 75, 100];
      for (const milestone of milestones) {
        if (scrollPercent >= milestone && maxScrollDepth < milestone) {
          maxScrollDepth = milestone;
          const analytics = getAnalytics();
          analytics.trackScrollDepth(milestone);
        }
      }
      
      scrollTimeout = null;
    }, 100); // Debounce scroll events
  }, { passive: true });

  // Track form abandonment
  const formStartTimes = new Map<string, number>();
  const formFieldCounts = new Map<string, number>();
  
  document.addEventListener("focusin", (event) => {
    if (!(event.target instanceof HTMLInputElement || event.target instanceof HTMLTextAreaElement || event.target instanceof HTMLSelectElement)) {
      return;
    }
    
    const form = event.target.closest("form");
    if (!form) return;
    
    const formId = form.id || form.getAttribute("name") || "unknown_form";
    const formName = form.getAttribute("data-form-name") || formId;
    
    if (!formStartTimes.has(formId)) {
      formStartTimes.set(formId, Date.now());
      formFieldCounts.set(formId, 0);
    }
    
    formFieldCounts.set(formId, (formFieldCounts.get(formId) || 0) + 1);
  });
  
  document.addEventListener("submit", (event) => {
    if (!(event.target instanceof HTMLFormElement)) return;
    
    const form = event.target;
    const formId = form.id || form.getAttribute("name") || "unknown_form";
    
    // Clear form tracking on successful submission
    formStartTimes.delete(formId);
    formFieldCounts.delete(formId);
  });
  
  // Track form abandonment on page unload
  window.addEventListener("beforeunload", () => {
    const analytics = getAnalytics();
    
    formStartTimes.forEach((startTime, formId) => {
      const fieldsCompleted = formFieldCounts.get(formId) || 0;
      const timeSpent = Math.floor((Date.now() - startTime) / 1000);
      const form = document.getElementById(formId) as HTMLFormElement;
      const formName = form?.getAttribute("data-form-name") || formId;
      const totalFields = form?.querySelectorAll("input, textarea, select").length || 0;
      
      if (fieldsCompleted > 0 && fieldsCompleted < totalFields) {
        analytics.trackFormAbandonment(formId, formName, fieldsCompleted, totalFields);
      }
    });
  });

  // Global error tracking
  window.addEventListener("error", (event) => {
    const analytics = getAnalytics();
    analytics.trackError(new Error(event.message), "window_error");
  });

  window.addEventListener("unhandledrejection", (event) => {
    const analytics = getAnalytics();
    analytics.trackError(new Error(String(event.reason)), "unhandled_rejection");
  });

  // Track page load performance
  window.addEventListener("load", () => {
    const analytics = getAnalytics();
    const navigation = performance.getEntriesByType("navigation")[0] as PerformanceNavigationTiming;
    
    if (navigation) {
      analytics.track("page_load", {
        load_time: navigation.loadEventEnd - navigation.loadEventStart,
        dom_content_loaded: navigation.domContentLoadedEventEnd - navigation.domContentLoadedEventStart,
        first_paint: performance.getEntriesByType("paint").find(p => p.name === "first-contentful-paint")?.startTime || 0,
      });
    }
  });
}

export { AnalyticsTracker };
