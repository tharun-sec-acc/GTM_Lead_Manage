"use client";

import { useParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { getApiBase } from "../../../lib/api-config";

type Section = {
  id?: string;
  type: string;
  heading?: string;
  subheading?: string;
  body?: string;
  label?: string;
  url?: string;
  image_url?: string;
  items?: { title?: string; description?: string; quote?: string; name?: string }[];
};

type PublicPage = {
  slug: string;
  title: string;
  description: string | null;
  sections: Section[];
  seo_title: string | null;
  seo_description: string | null;
  theme: { primary_color?: string; background?: string };
  form: {
    fields: { name: string; label?: string; required?: boolean }[] | null;
    requires_consent: boolean;
    consent_text: string | null;
    success_message: string | null;
    redirect_url: string | null;
  } | null;
  requires_consent: boolean;
  success_message: string | null;
  redirect_url: string | null;
};

function utmFromLocation(): Record<string, string> {
  if (typeof window === "undefined") return {};
  const params = new URLSearchParams(window.location.search);
  const out: Record<string, string> = {};
  for (const key of ["utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content"]) {
    const v = params.get(key);
    if (v) out[key] = v;
  }
  return out;
}

export default function PublicLandingPage() {
  const params = useParams<{ slug: string }>();
  const slug = params?.slug ?? "";
  const [page, setPage] = useState<PublicPage | null>(null);
  const [notFound, setNotFound] = useState(false);
  const [form, setForm] = useState<Record<string, string>>({ name: "", email: "", phone: "", company: "", message: "" });
  const [consent, setConsent] = useState(false);
  const [honeypot, setHoneypot] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [done, setDone] = useState<{ message: string; redirect: string | null } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const API = getApiBase();
  const primary = page?.theme?.primary_color || "#0f172a";

  useEffect(() => {
    if (!slug) return;
    let cancelled = false;
    (async () => {
      try {
        const res = await fetch(`${API}/api/public/landing/${encodeURIComponent(slug)}`, { cache: "no-store" });
        if (!res.ok) {
          if (!cancelled) setNotFound(true);
          return;
        }
        const data: PublicPage = await res.json();
        if (cancelled) return;
        setPage(data);
        document.title = data.seo_title || data.title;
        const meta = document.querySelector('meta[name="description"]');
        if (meta && data.seo_description) meta.setAttribute("content", data.seo_description);
        // Track the view.
        fetch(`${API}/api/public/landing/${encodeURIComponent(slug)}/events`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            event_type: "view",
            utm: utmFromLocation(),
            referrer: typeof document !== "undefined" ? document.referrer || null : null,
          }),
        }).catch(() => undefined);
      } catch {
        if (!cancelled) setNotFound(true);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [slug, API]);

  const sections = useMemo(() => page?.sections ?? [], [page]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!page) return;
    setSubmitting(true);
    setError(null);
    try {
      const res = await fetch(`${API}/api/public/landing/${encodeURIComponent(slug)}/submit`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: form.name || null,
          email: form.email || null,
          phone: form.phone || null,
          company: form.company || null,
          message: form.message || null,
          consent,
          honeypot,
          utm: utmFromLocation(),
          landing_page: `/p/${slug}`,
          referrer: typeof document !== "undefined" ? document.referrer || null : null,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setError(data.detail || "Something went wrong. Please try again.");
        return;
      }
      const redirect = data.redirect_url || page.redirect_url;
      if (redirect) {
        window.location.href = redirect;
        return;
      }
      setDone({ message: data.message || page.success_message || "Thanks — we will be in touch.", redirect: null });
    } catch {
      setError("Network error. Please try again.");
    } finally {
      setSubmitting(false);
    }
  }

  if (notFound) {
    return (
      <main style={{ minHeight: "100vh", display: "grid", placeItems: "center", fontFamily: "system-ui" }}>
        <div style={{ textAlign: "center" }}>
          <h1 style={{ fontSize: 28 }}>Page not found</h1>
          <p style={{ color: "var(--ip-muted)" }}>This page is unavailable or has been unpublished.</p>
        </div>
      </main>
    );
  }
  if (!page) {
    return (
      <main style={{ minHeight: "100vh", display: "grid", placeItems: "center", fontFamily: "system-ui", color: "var(--ip-muted)" }}>
        Loading…
      </main>
    );
  }

  const bg = page.theme?.background || "#ffffff";
  const inputStyle: React.CSSProperties = {
    width: "100%",
    padding: "10px 12px",
    border: "1px solid var(--ip-line)",
    borderRadius: 8,
    fontSize: 14,
    boxSizing: "border-box",
  };

  function renderSection(s: Section, idx: number) {
    const key = s.id || `${s.type}-${idx}`;
    switch (s.type) {
      case "hero":
        return (
          <section key={key} style={{ padding: "72px 24px", textAlign: "center", background: "linear-gradient(180deg,var(--ip-paper),var(--ip-surface))" }}>
            {s.image_url ? <img src={s.image_url} alt="" style={{ maxWidth: 720, width: "100%", borderRadius: 12, marginBottom: 24 }} /> : null}
            <h1 style={{ fontSize: 42, margin: "0 0 12px", color: "var(--ip-ink)" }}>{s.heading}</h1>
            {s.subheading ? <p style={{ fontSize: 18, color: "var(--ip-muted)", maxWidth: 640, margin: "0 auto 24px" }}>{s.subheading}</p> : null}
            {s.label && s.url ? (
              <a href={s.url} style={{ display: "inline-block", background: primary, color: "#fff", padding: "12px 28px", borderRadius: 10, textDecoration: "none", fontWeight: 600 }}>
                {s.label}
              </a>
            ) : null}
          </section>
        );
      case "text":
        return (
          <section key={key} style={{ padding: "40px 24px", maxWidth: 720, margin: "0 auto" }}>
            {s.heading ? <h2 style={{ fontSize: 28, color: "var(--ip-ink)" }}>{s.heading}</h2> : null}
            {s.body ? <p style={{ fontSize: 16, lineHeight: 1.7, color: "var(--ip-ink)", whiteSpace: "pre-wrap" }}>{s.body}</p> : null}
          </section>
        );
      case "features":
        return (
          <section key={key} style={{ padding: "48px 24px", maxWidth: 960, margin: "0 auto" }}>
            {s.heading ? <h2 style={{ textAlign: "center", fontSize: 30, color: "var(--ip-ink)", marginBottom: 32 }}>{s.heading}</h2> : null}
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(220px,1fr))", gap: 20 }}>
              {(s.items || []).map((item, i) => (
                <div key={i} style={{ border: "1px solid var(--ip-line)", borderRadius: 12, padding: 20, background: "var(--ip-surface)" }}>
                  <h3 style={{ margin: "0 0 8px", fontSize: 17, color: "var(--ip-ink)" }}>{item.title}</h3>
                  <p style={{ margin: 0, fontSize: 14, color: "var(--ip-muted)", lineHeight: 1.6 }}>{item.description}</p>
                </div>
              ))}
            </div>
          </section>
        );
      case "testimonials":
        return (
          <section key={key} style={{ padding: "48px 24px", background: "var(--ip-paper)" }}>
            {s.heading ? <h2 style={{ textAlign: "center", fontSize: 30, color: "var(--ip-ink)", marginBottom: 32 }}>{s.heading}</h2> : null}
            <div style={{ maxWidth: 960, margin: "0 auto", display: "grid", gap: 16 }}>
              {(s.items || []).map((item, i) => (
                <blockquote key={i} style={{ margin: 0, background: "var(--ip-surface)", borderRadius: 12, padding: 24, border: "1px solid var(--ip-line)" }}>
                  <p style={{ margin: "0 0 12px", fontSize: 16, color: "var(--ip-ink)", fontStyle: "italic" }}>“{item.quote}”</p>
                  <footer style={{ fontSize: 14, color: "var(--ip-muted)" }}>{item.name}</footer>
                </blockquote>
              ))}
            </div>
          </section>
        );
      case "stats":
        return (
          <section key={key} style={{ padding: "48px 24px" }}>
            <div style={{ maxWidth: 960, margin: "0 auto", display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(160px,1fr))", gap: 20, textAlign: "center" }}>
              {(s.items || []).map((item, i) => (
                <div key={i}>
                  <div style={{ fontSize: 32, fontWeight: 700, color: primary }}>{item.title}</div>
                  <div style={{ fontSize: 14, color: "var(--ip-muted)" }}>{item.description}</div>
                </div>
              ))}
            </div>
          </section>
        );
      case "image":
        return s.image_url ? (
          <section key={key} style={{ padding: "24px" }}>
            <img src={s.image_url} alt={s.heading || ""} style={{ display: "block", maxWidth: 960, width: "100%", margin: "0 auto", borderRadius: 12 }} />
            {s.body ? <p style={{ textAlign: "center", color: "var(--ip-muted)", marginTop: 12 }}>{s.body}</p> : null}
          </section>
        ) : null;
      case "cta":
        return (
          <section key={key} style={{ padding: "56px 24px", textAlign: "center", background: primary }}>
            <h2 style={{ color: "#fff", fontSize: 30, margin: "0 0 12px" }}>{s.heading || "Ready to get started?"}</h2>
            {s.body ? <p style={{ color: "#e2e8f0", maxWidth: 560, margin: "0 auto 24px" }}>{s.body}</p> : null}
            {s.label && s.url ? (
              <a href={s.url} style={{ display: "inline-block", background: "var(--ip-surface)", color: primary, padding: "12px 28px", borderRadius: 10, textDecoration: "none", fontWeight: 600 }}>
                {s.label}
              </a>
            ) : null}
          </section>
        );
      case "divider":
        return <hr key={key} style={{ border: "none", borderTop: "1px solid var(--ip-line)", margin: "32px auto", maxWidth: 960 }} />;
      case "form":
        return null; // rendered once below the sections
      default:
        return null;
    }
  }

  const hasFormSection = sections.some((s) => s.type === "form");
  const showForm = page.form !== null || hasFormSection;

  return (
    <main style={{ minHeight: "100vh", background: bg, fontFamily: "system-ui, -apple-system, sans-serif", color: "var(--ip-ink)" }}>
      {sections.filter((s) => s.type !== "form").map(renderSection)}
      {showForm ? (
        <section id="form" style={{ padding: "56px 24px", maxWidth: 560, margin: "0 auto" }}>
          {done ? (
            <div style={{ textAlign: "center", padding: 32, border: "1px solid var(--ip-line)", borderRadius: 12, background: "var(--ip-surface)" }}>
              <h2 style={{ marginTop: 0 }}>Thank you</h2>
              <p style={{ color: "var(--ip-muted)" }}>{done.message}</p>
            </div>
          ) : (
            <form onSubmit={submit} style={{ display: "grid", gap: 14, background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 14, padding: 28 }}>
              <h2 style={{ margin: 0, fontSize: 24 }}>{page.title}</h2>
              {page.description ? <p style={{ margin: 0, color: "var(--ip-muted)", fontSize: 14 }}>{page.description}</p> : null}
              {(["name", "email", "phone", "company"] as const).map((field) => (
                <input
                  key={field}
                  style={inputStyle}
                  placeholder={field === "email" ? "Work email *" : field[0].toUpperCase() + field.slice(1)}
                  type={field === "email" ? "email" : "text"}
                  value={form[field]}
                  onChange={(e) => setForm((f) => ({ ...f, [field]: e.target.value }))}
                  required={field === "email"}
                />
              ))}
              <textarea
                style={{ ...inputStyle, minHeight: 90, resize: "vertical" }}
                placeholder="How can we help?"
                value={form.message}
                onChange={(e) => setForm((f) => ({ ...f, message: e.target.value }))}
              />
              {/* Honeypot — hidden from humans */}
              <input
                type="text"
                name="company_url"
                value={honeypot}
                onChange={(e) => setHoneypot(e.target.value)}
                style={{ position: "absolute", left: -9999, opacity: 0, height: 0 }}
                tabIndex={-1}
                autoComplete="off"
              />
              {page.requires_consent || page.form?.requires_consent ? (
                <label style={{ display: "flex", gap: 8, fontSize: 13, color: "var(--ip-muted)" }}>
                  <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} required />
                  {page.form?.consent_text || "I agree to be contacted about this offer."}
                </label>
              ) : null}
              {error ? <p style={{ margin: 0, color: "#dc2626", fontSize: 14 }}>{error}</p> : null}
              <button
                type="submit"
                disabled={submitting}
                style={{ background: primary, color: "#fff", border: "none", borderRadius: 10, padding: "12px 20px", fontSize: 15, fontWeight: 600, cursor: submitting ? "wait" : "pointer" }}
              >
                {submitting ? "Sending…" : "Get started"}
              </button>
            </form>
          )}
        </section>
      ) : null}
      <footer style={{ padding: "32px 24px", textAlign: "center", color: "var(--ip-faint)", fontSize: 13 }}>
        Powered by InsightPilots
      </footer>
    </main>
  );
}
