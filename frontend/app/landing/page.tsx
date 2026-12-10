"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../lib/auth-context";

const SECTION_TYPES = ["hero", "text", "features", "testimonials", "stats", "image", "cta", "form", "divider"] as const;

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

type LandingPage = {
  id: string;
  slug: string;
  title: string;
  status: string;
  description: string | null;
  sections: Section[];
  seo_title: string | null;
  seo_description: string | null;
  requires_consent: boolean;
  success_message: string | null;
  redirect_url: string | null;
  view_count: number;
  submission_count: number;
  updated_at: string;
};

type Stats = { view_count: number; submission_count: number; events: Record<string, number> };

const input: React.CSSProperties = {
  width: "100%",
  padding: "8px 10px",
  border: "1px solid #e2e8f0",
  borderRadius: 8,
  fontSize: 14,
  boxSizing: "border-box",
};

const btn = (primary = false): React.CSSProperties => ({
  padding: "7px 14px",
  borderRadius: 8,
  border: primary ? "none" : "1px solid #cbd5e1",
  background: primary ? "#0f172a" : "#fff",
  color: primary ? "#fff" : "#334155",
  fontSize: 13,
  fontWeight: 600,
  cursor: "pointer",
});

function slugify(text: string) {
  return text.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 100);
}

export default function LandingPagesPage() {
  const { fetchWithAuth } = useAuth();
  const [pages, setPages] = useState<LandingPage[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState<LandingPage | null>(null);
  const [isNew, setIsNew] = useState(false);
  const [stats, setStats] = useState<Stats | null>(null);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetchWithAuth("/api/landing-pages");
      if (res.ok) setPages(await res.json());
      else setError("Failed to load landing pages.");
    } catch {
      setError("Failed to load landing pages.");
    } finally {
      setLoading(false);
    }
  }, [fetchWithAuth]);

  useEffect(() => {
    load();
  }, [load]);

  async function showStats(id: string) {
    const res = await fetchWithAuth(`/api/landing-pages/${id}/stats`);
    if (res.ok) setStats(await res.json());
  }

  async function act(id: string, action: "publish" | "unpublish" | "duplicate") {
    const res = await fetchWithAuth(`/api/landing-pages/${id}/${action}`, { method: "POST" });
    if (res.ok) await load();
  }

  async function remove(id: string) {
    if (!window.confirm("Archive this landing page? It will stop being publicly accessible.")) return;
    const res = await fetchWithAuth(`/api/landing-pages/${id}`, { method: "DELETE" });
    if (res.ok) await load();
  }

  async function save() {
    if (!editing) return;
    setSaving(true);
    setError(null);
    try {
      const payload = {
        title: editing.title,
        slug: editing.slug || slugify(editing.title),
        description: editing.description,
        sections: editing.sections,
        seo_title: editing.seo_title,
        seo_description: editing.seo_description,
        requires_consent: editing.requires_consent,
        success_message: editing.success_message,
        redirect_url: editing.redirect_url,
        status: editing.status,
      };
      const res = isNew
        ? await fetchWithAuth("/api/landing-pages", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) })
        : await fetchWithAuth(`/api/landing-pages/${editing.id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setError(data.detail || "Save failed.");
        return;
      }
      setEditing(null);
      setIsNew(false);
      await load();
    } finally {
      setSaving(false);
    }
  }

  function updateSection(idx: number, patch: Partial<Section>) {
    if (!editing) return;
    const sections = editing.sections.map((s, i) => (i === idx ? { ...s, ...patch } : s));
    setEditing({ ...editing, sections });
  }

  function addSection() {
    if (!editing) return;
    setEditing({ ...editing, sections: [...editing.sections, { type: "text", id: `s${Date.now()}` }] });
  }

  function removeSection(idx: number) {
    if (!editing) return;
    setEditing({ ...editing, sections: editing.sections.filter((_, i) => i !== idx) });
  }

  function moveSection(idx: number, dir: -1 | 1) {
    if (!editing) return;
    const sections = [...editing.sections];
    const j = idx + dir;
    if (j < 0 || j >= sections.length) return;
    [sections[idx], sections[j]] = [sections[j], sections[idx]];
    setEditing({ ...editing, sections });
  }

  if (editing) {
    return (
      <div style={{ padding: 24, maxWidth: 860, margin: "0 auto", fontFamily: "system-ui" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 20 }}>
          <h1 style={{ fontSize: 22, margin: 0 }}>{isNew ? "New landing page" : `Edit: ${editing.title}`}</h1>
          <button style={btn()} onClick={() => { setEditing(null); setIsNew(false); }}>← Back</button>
        </div>
        {error ? <p style={{ color: "#dc2626" }}>{error}</p> : null}
        <div style={{ display: "grid", gap: 12, background: "#fff", border: "1px solid #e2e8f0", borderRadius: 12, padding: 20 }}>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
            <label style={{ fontSize: 13, color: "#475569" }}>Title
              <input style={{ ...input, marginTop: 4 }} value={editing.title} onChange={(e) => setEditing({ ...editing, title: e.target.value })} />
            </label>
            <label style={{ fontSize: 13, color: "#475569" }}>Public slug (/p/…)
              <input style={{ ...input, marginTop: 4 }} value={editing.slug} placeholder={slugify(editing.title)} onChange={(e) => setEditing({ ...editing, slug: slugify(e.target.value) })} />
            </label>
          </div>
          <label style={{ fontSize: 13, color: "#475569" }}>Description
            <textarea style={{ ...input, marginTop: 4, minHeight: 60 }} value={editing.description || ""} onChange={(e) => setEditing({ ...editing, description: e.target.value })} />
          </label>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
            <label style={{ fontSize: 13, color: "#475569" }}>SEO title
              <input style={{ ...input, marginTop: 4 }} value={editing.seo_title || ""} onChange={(e) => setEditing({ ...editing, seo_title: e.target.value })} />
            </label>
            <label style={{ fontSize: 13, color: "#475569" }}>SEO description
              <input style={{ ...input, marginTop: 4 }} value={editing.seo_description || ""} onChange={(e) => setEditing({ ...editing, seo_description: e.target.value })} />
            </label>
          </div>
          <label style={{ fontSize: 13, color: "#475569" }}>Success message
            <input style={{ ...input, marginTop: 4 }} value={editing.success_message || ""} onChange={(e) => setEditing({ ...editing, success_message: e.target.value })} />
          </label>
          <label style={{ fontSize: 13, color: "#475569" }}>Redirect URL after submit (optional)
            <input style={{ ...input, marginTop: 4 }} value={editing.redirect_url || ""} onChange={(e) => setEditing({ ...editing, redirect_url: e.target.value })} />
          </label>
          <label style={{ display: "flex", gap: 8, fontSize: 13, color: "#475569" }}>
            <input type="checkbox" checked={editing.requires_consent} onChange={(e) => setEditing({ ...editing, requires_consent: e.target.checked })} />
            Require consent before capturing leads
          </label>
          <label style={{ fontSize: 13, color: "#475569" }}>Status
            <select style={{ ...input, marginTop: 4 }} value={editing.status} onChange={(e) => setEditing({ ...editing, status: e.target.value })}>
              <option value="draft">Draft</option>
              <option value="published">Published</option>
              <option value="archived">Archived</option>
            </select>
          </label>
        </div>

        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", margin: "24px 0 12px" }}>
          <h2 style={{ fontSize: 16, margin: 0 }}>Sections</h2>
          <button style={btn(true)} onClick={addSection}>+ Add section</button>
        </div>
        {editing.sections.map((s, idx) => (
          <div key={s.id || idx} style={{ background: "#fff", border: "1px solid #e2e8f0", borderRadius: 12, padding: 16, marginBottom: 12 }}>
            <div style={{ display: "flex", gap: 8, alignItems: "center", marginBottom: 10 }}>
              <select style={{ ...input, width: 160 }} value={s.type} onChange={(e) => updateSection(idx, { type: e.target.value })}>
                {SECTION_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
              </select>
              <span style={{ flex: 1 }} />
              <button style={btn()} onClick={() => moveSection(idx, -1)} disabled={idx === 0}>↑</button>
              <button style={btn()} onClick={() => moveSection(idx, 1)} disabled={idx === editing.sections.length - 1}>↓</button>
              <button style={btn()} onClick={() => removeSection(idx)}>Remove</button>
            </div>
            {s.type !== "divider" && s.type !== "form" ? (
              <div style={{ display: "grid", gap: 8 }}>
                <input style={input} placeholder="Heading" value={s.heading || ""} onChange={(e) => updateSection(idx, { heading: e.target.value })} />
                {(s.type === "hero" || s.type === "cta" || s.type === "text") ? (
                  <input style={input} placeholder={s.type === "text" ? "Body text" : "Subheading / body"} value={s.subheading || s.body || ""} onChange={(e) => updateSection(idx, s.type === "text" ? { body: e.target.value } : { subheading: e.target.value })} />
                ) : null}
                {(s.type === "hero" || s.type === "cta") ? (
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                    <input style={input} placeholder="Button label" value={s.label || ""} onChange={(e) => updateSection(idx, { label: e.target.value })} />
                    <input style={input} placeholder="Button URL (#form, https://…)" value={s.url || ""} onChange={(e) => updateSection(idx, { url: e.target.value })} />
                  </div>
                ) : null}
                {s.type === "image" ? (
                  <input style={input} placeholder="Image URL" value={s.image_url || ""} onChange={(e) => updateSection(idx, { image_url: e.target.value })} />
                ) : null}
                {s.type === "text" && s.body === undefined ? null : null}
                {["features", "testimonials", "stats"].includes(s.type) ? (
                  <textarea
                    style={{ ...input, minHeight: 90, fontFamily: "monospace", fontSize: 12 }}
                    placeholder='Items as JSON: [{"title":"…","description":"…"}]'
                    value={JSON.stringify(s.items || [])}
                    onChange={(e) => {
                      try {
                        updateSection(idx, { items: JSON.parse(e.target.value) });
                      } catch {
                        // keep typing; invalid JSON is ignored until it parses
                      }
                    }}
                  />
                ) : null}
              </div>
            ) : (
              <p style={{ margin: 0, fontSize: 13, color: "#64748b" }}>
                {s.type === "form" ? "Renders the page's lead-capture form at this position." : "Horizontal divider."}
              </p>
            )}
          </div>
        ))}

        <div style={{ display: "flex", gap: 10, marginTop: 20 }}>
          <button style={btn(true)} onClick={save} disabled={saving}>{saving ? "Saving…" : "Save page"}</button>
          <button style={btn()} onClick={() => { setEditing(null); setIsNew(false); }}>Cancel</button>
        </div>
      </div>
    );
  }

  return (
    <div style={{ padding: 24, maxWidth: 1100, margin: "0 auto", fontFamily: "system-ui" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 20 }}>
        <div>
          <h1 style={{ fontSize: 22, margin: 0 }}>Landing Pages</h1>
          <p style={{ margin: "4px 0 0", color: "#64748b", fontSize: 13 }}>Hosted acquisition pages at <code>/p/&lt;slug&gt;</code> with built-in lead capture, UTM tracking and conversion analytics.</p>
        </div>
        <button style={btn(true)} onClick={() => { setIsNew(true); setEditing({ id: "", slug: "", title: "", status: "draft", description: null, sections: [{ type: "hero", id: "s1", heading: "", subheading: "" }, { type: "form", id: "s2" }], seo_title: null, seo_description: null, requires_consent: true, success_message: null, redirect_url: null, view_count: 0, submission_count: 0, updated_at: "" } as LandingPage); }}>+ New page</button>
      </div>
      {error ? <p style={{ color: "#dc2626" }}>{error}</p> : null}
      {stats ? (
        <div style={{ background: "#fff", border: "1px solid #e2e8f0", borderRadius: 12, padding: 16, marginBottom: 16 }}>
          <div style={{ display: "flex", justifyContent: "space-between" }}>
            <strong>Stats</strong>
            <button style={btn()} onClick={() => setStats(null)}>Close</button>
          </div>
          <p style={{ fontSize: 14, color: "#334155" }}>
            Views: {stats.view_count} · Submissions: {stats.submission_count} · Events: {JSON.stringify(stats.events)}
          </p>
        </div>
      ) : null}
      {loading ? <p style={{ color: "#64748b" }}>Loading…</p> : pages.length === 0 ? (
        <div style={{ background: "#fff", border: "1px dashed #cbd5e1", borderRadius: 12, padding: 40, textAlign: "center", color: "#64748b" }}>
          No landing pages yet. Create your first acquisition page.
        </div>
      ) : (
        <div style={{ display: "grid", gap: 12 }}>
          {pages.map((p) => (
            <div key={p.id} style={{ background: "#fff", border: "1px solid #e2e8f0", borderRadius: 12, padding: 18, display: "flex", gap: 16, alignItems: "center", flexWrap: "wrap" }}>
              <div style={{ flex: 1, minWidth: 220 }}>
                <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                  <strong>{p.title}</strong>
                  <span style={{ fontSize: 11, padding: "2px 8px", borderRadius: 999, background: p.status === "published" ? "#dcfce7" : p.status === "archived" ? "#fee2e2" : "#fef3c7", color: p.status === "published" ? "#166534" : p.status === "archived" ? "#991b1b" : "#92400e" }}>{p.status}</span>
                </div>
                <div style={{ fontSize: 13, color: "#64748b", marginTop: 4 }}>
                  /p/{p.slug} · {p.sections.length} sections · {p.view_count} views · {p.submission_count} leads
                </div>
              </div>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                <button style={btn()} onClick={() => navigator.clipboard?.writeText(`${window.location.origin}/p/${p.slug}`)}>Copy link</button>
                <button style={btn()} onClick={() => showStats(p.id)}>Stats</button>
                <button style={btn()} onClick={() => { setIsNew(false); setEditing(p); }}>Edit</button>
                {p.status !== "published" ? <button style={btn(true)} onClick={() => act(p.id, "publish")}>Publish</button> : <button style={btn()} onClick={() => act(p.id, "unpublish")}>Unpublish</button>}
                <button style={btn()} onClick={() => act(p.id, "duplicate")}>Duplicate</button>
                {p.status !== "archived" ? <button style={btn()} onClick={() => remove(p.id)}>Archive</button> : null}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
