"use client";

import React, { createContext, useContext, useEffect, useState } from "react";
import { useRouter, usePathname } from "next/navigation";
import { getApiBase } from "./api-config";

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  avatar_url?: string | null;
  is_active: boolean;
  is_verified: boolean;
  is_superadmin: boolean;
}

export interface OrganizationProfile {
  id: string;
  name: string;
  slug: string;
  domain?: string | null;
  plan: string;
  status: string;
  role?: string;
}

interface AuthContextType {
  user: UserProfile | null;
  organization: OrganizationProfile | null;
  organizations: OrganizationProfile[];
  token: string | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  login: (email: string, password: string, redirectTo?: string) => Promise<void>;
  register: (data: { email: string; password: string; full_name: string; organization_name?: string; invitation_token?: string }) => Promise<{ verification_token?: string | null; verification_email_sent?: boolean }>;
  logout: () => Promise<void>;
  switchOrganization: (orgId: string) => Promise<void>;
  refreshUser: () => Promise<void>;
  fetchWithAuth: (url: string, init?: RequestInit) => Promise<Response>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

const getEndpoint = (path: string) => {
  const base = getApiBase();
  const cleanPath = path.startsWith("/") ? path : `/${path}`;
  return base ? `${base}${cleanPath}` : cleanPath;
};

// FastAPI returns `detail` either as a string or as a list of validation
// errors. Rendering the list directly produced "[object Object]" in the form.
const apiErrorMessage = (detail: unknown, fallback: string): string => {
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) =>
        item && typeof item === "object" && typeof (item as { msg?: unknown }).msg === "string"
          ? (item as { msg: string }).msg
          : ""
      )
      .filter(Boolean);
    if (messages.length > 0) return messages.join(" ");
  }
  return fallback;
};

const PUBLIC_ROUTES = [
  "/",
  "/login",
  "/register",
  "/forgot-password",
  "/reset-password",
  "/verify-email",
  "/auth/callback",
  "/demo",
];

function loginDestination(target?: string): string {
  if (!target || !target.startsWith("/") || target.startsWith("//") || /[\\\s\x00-\x1f\x7f]/.test(target)) {
    return "/dashboard";
  }

  const base = new URL(window.location.origin);
  const url = new URL(target, base);
  if (url.origin !== base.origin || url.pathname.startsWith("//")) return "/dashboard";
  return url.pathname + url.search + url.hash;
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [organization, setOrganization] = useState<OrganizationProfile | null>(null);
  const [organizations, setOrganizations] = useState<OrganizationProfile[]>([]);
  const [token, setToken] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const router = useRouter();
  const pathname = usePathname();

  const isPublicRoute = (path: string) => {
    if (PUBLIC_ROUTES.includes(path)) return true;
    return [
      "/invite/",
      "/book/",
      "/invoice/",
      "/p/",
      "/call/",
      "/public/",
      "/client-portal/",
    ].some((prefix) => path.startsWith(prefix));
  };

  const loadCurrentUser = async (jwtToken?: string | null) => {
    let activeToken = jwtToken !== undefined ? jwtToken : (typeof window !== "undefined" ? localStorage.getItem("gtm_access_token") : null);

    try {
      const headers: Record<string, string> = {};
      if (activeToken) {
        headers["Authorization"] = `Bearer ${activeToken}`;
      }

      // 1. Attempt /auth/me with Bearer token or HttpOnly cookie
      let res: Response;
      try {
        res = await fetch(getEndpoint("/auth/me"), {
          headers,
          credentials: "include",
        });
      } catch {
        // Offline or connection refused
        return;
      }

      // 2. If unauthorized, attempt cookie-based refresh token rotation
      if (res.status === 401) {
        try {
          const refreshRes = await fetch(getEndpoint("/auth/refresh"), {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            credentials: "include",
          });
          if (refreshRes.ok) {
            const refreshData = await refreshRes.json();
            activeToken = refreshData.access_token;
            if (activeToken && typeof window !== "undefined") {
              localStorage.setItem("gtm_access_token", activeToken);
            }
            res = await fetch(getEndpoint("/auth/me"), {
              headers: { Authorization: `Bearer ${activeToken}` },
              credentials: "include",
            });
          }
        } catch {
          // Refresh attempt failed
        }
      }

      if (res.ok) {
        const data = await res.json();
        setUser({
          id: data.id,
          email: data.email,
          full_name: data.full_name,
          avatar_url: data.avatar_url,
          is_active: data.is_active,
          is_verified: data.is_verified,
          is_superadmin: data.is_superadmin,
        });
        if (data.active_organization) {
          setOrganization(data.active_organization);
        }
        if (data.organizations) {
          setOrganizations(data.organizations);
        }
        setToken(activeToken);
        if (activeToken && typeof window !== "undefined") {
          localStorage.setItem("gtm_access_token", activeToken);
        }
      } else {
        // Token invalid or expired
        if (typeof window !== "undefined") {
          localStorage.removeItem("gtm_access_token");
        }
        setUser(null);
        setOrganization(null);
        setOrganizations([]);
        setToken(null);
      }
    } catch {
      // Offline or network error
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    loadCurrentUser();
  }, []);

  useEffect(() => {
    if (!isLoading && !user && !isPublicRoute(pathname) && !document.getElementById("workspace-page-not-found")) {
      router.push(`/login?redirect=${encodeURIComponent(pathname)}`);
    }
  }, [isLoading, user, pathname]);

  const login = async (email: string, password: string, redirectTo?: string) => {
    setIsLoading(true);
    try {
      let res: Response;
      try {
        res = await fetch(getEndpoint("/auth/login"), {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email, password }),
          credentials: "include",
        });
      } catch (networkErr: any) {
        throw new Error("Unable to connect to the backend server. Please ensure the backend API is running on port 8000.");
      }

      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: "Login failed" }));
        throw new Error(apiErrorMessage(err.detail, "Invalid email or password"));
      }

      const data = await res.json();
      if (typeof window !== "undefined") {
        localStorage.setItem("gtm_access_token", data.access_token);
      }
      setToken(data.access_token);
      await loadCurrentUser(data.access_token);
      router.push(loginDestination(redirectTo));
    } finally {
      setIsLoading(false);
    }
  };

  const register = async (data: { email: string; password: string; full_name: string; organization_name?: string; invitation_token?: string }) => {
    setIsLoading(true);
    try {
      let res: Response;
      try {
        res = await fetch(getEndpoint("/auth/register"), {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(data),
          credentials: "include",
        });
      } catch (networkErr: any) {
        throw new Error("Unable to connect to the backend server. Please ensure the backend API is running on port 8000.");
      }

      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: "Registration failed" }));
        throw new Error(apiErrorMessage(err.detail, "Registration failed"));
      }

      // Registration no longer signs the visitor in: the address has to be
      // verified first, so hold the token back and let the UI show next steps.
      const resData = await res.json();
      return {
        verification_token: resData.verification_token ?? null,
        verification_email_sent: Boolean(resData.verification_email_sent),
      };
    } finally {
      setIsLoading(false);
    }
  };

  const logout = async () => {
    setIsLoading(true);
    try {
      const activeToken = token || (typeof window !== "undefined" ? localStorage.getItem("gtm_access_token") : null);
      await fetch(getEndpoint("/auth/logout"), {
        method: "POST",
        headers: activeToken ? { Authorization: `Bearer ${activeToken}` } : undefined,
        credentials: "include",
      });
    } catch {
      // quiet catch
    } finally {
      if (typeof window !== "undefined") {
        localStorage.removeItem("gtm_access_token");
      }
      setUser(null);
      setOrganization(null);
      setOrganizations([]);
      setToken(null);
      setIsLoading(false);
      router.push("/login");
    }
  };

  const switchOrganization = async (orgId: string) => {
    if (!token) return;
    setIsLoading(true);
    try {
      const res = await fetch(getEndpoint(`/auth/switch-org/${orgId}`), {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
        },
        credentials: "include",
      });
      if (res.ok) {
        const data = await res.json();
        if (typeof window !== "undefined") {
          localStorage.setItem("gtm_access_token", data.access_token);
        }
        setToken(data.access_token);
        await loadCurrentUser(data.access_token);
      }
    } finally {
      setIsLoading(false);
    }
  };

  const refreshUser = async () => {
    await loadCurrentUser();
  };

  const fetchWithAuth = async (url: string, init?: RequestInit): Promise<Response> => {
    const headers = new Headers(init?.headers || {});
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }
    if (organization?.id) {
      headers.set("X-Organization-Id", organization.id);
    }
    // Distributed request tracing
    const traceId = typeof crypto !== "undefined" && crypto.randomUUID ? crypto.randomUUID() : Math.random().toString(36).substring(2);
    if (!headers.has("X-Trace-Id")) {
      headers.set("X-Trace-Id", traceId);
    }
    if (!headers.has("X-Request-Id")) {
      headers.set("X-Request-Id", traceId);
    }

    const targetUrl = url.startsWith("http") ? url : getEndpoint(url);
    const response = await fetch(targetUrl, {
      ...init,
      headers,
      credentials: "include",
    });

    if (!response.ok) {
      const respTraceId = response.headers.get("X-Trace-Id") || traceId;
      console.warn(`[Security/Audit] API Response ${response.status} on ${url} [trace_id: ${respTraceId}]`);
    }

    return response;
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        organization,
        organizations,
        token,
        isAuthenticated: !!user,
        isLoading,
        login,
        register,
        logout,
        switchOrganization,
        refreshUser,
        fetchWithAuth,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
}
