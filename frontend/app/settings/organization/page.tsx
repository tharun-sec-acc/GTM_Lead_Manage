"use client";

import React, { useEffect, useState } from "react";
import { useAuth } from "../../../lib/auth-context";
import { getApiBase } from "../../../lib/api-config";

const API_BASE = getApiBase();

export default function OrganizationSettingsPage() {
 const { organization, token, fetchWithAuth } = useAuth();
 const [orgData, setOrgData] = useState<any>(null);
 const [name, setName] = useState("");
 const [domain, setDomain] = useState("");
 const [saving, setSaving] = useState(false);
 const [statusMsg, setStatusMsg] = useState<string | null>(null);
 const [errorMsg, setErrorMsg] = useState<string | null>(null);
 const [orgUnits, setOrgUnits] = useState<{ id: string; name: string; unit_type: string; region?: string }[]>([]);
 const [newUnitName, setNewUnitName] = useState("");
 const [mfaRequired, setMfaRequired] = useState(false);
 const [ssoEnforced, setSsoEnforced] = useState(false);
 const [customDomain, setCustomDomain] = useState("");
 const [primaryColor] = useState("#4f46e5");

 useEffect(() => {
 const fetchOrg = async () => {
 try {
 const res = await fetchWithAuth(`${API_BASE}/organizations/current`);
 if (res.ok) {
 const data = await res.json();
 setOrgData(data);
 setName(data.name || "");
 setDomain(data.domain || "");
 }
 } catch {
        // quiet catch
 }
 };
 fetchOrg();
 fetchWithAuth(`${API_BASE}/admin/org-units`).then(r => r.ok ? r.json() : []).then(setOrgUnits).catch(() => {});
 fetchWithAuth(`${API_BASE}/admin/security-policy`).then(r => r.ok ? r.json() : null).then(p => {
   if (p) { setMfaRequired(!!p.mfa_required); setSsoEnforced(!!p.sso_enforced); }
 }).catch(() => {});
 fetchWithAuth(`${API_BASE}/admin/white-label`).then(r => r.ok ? r.json() : null).then(w => {
   if (w) { setCustomDomain(w.custom_domain || ""); }
 }).catch(() => {});
 }, [organization?.id, token]);

 const handleSave = async (e: React.FormEvent) => {
 e.preventDefault();
 setSaving(true);
 setStatusMsg(null);
 setErrorMsg(null);
 try {
 const res = await fetchWithAuth(`${API_BASE}/organizations/current`, {
 method: "PUT",
 headers: { "Content-Type": "application/json" },
 body: JSON.stringify({ name, domain: domain.trim() || null }),
 });
 if (!res.ok) {
 const err = await res.json().catch(() => ({ detail: "Update failed" }));
 throw new Error(err.detail || "Failed to update organization");
 }
 const updated = await res.json();
 setOrgData(updated);
 setStatusMsg("Organization settings updated successfully.");
 } catch (err: any) {
 setErrorMsg(err.message || "Failed to update organization.");
 } finally {
 setSaving(false);
 }
 };

 return (
    <div style={{ maxWidth: 900, margin: "0 auto", padding: "32px 24px" }}>
      <div style={{ marginBottom: 32 }}>
        <h1 style={{ fontSize: 26, fontWeight: 700, color: "var(--ip-ink)", margin: "0 0 8px 0" }}>
 Organization Settings
        </h1>
        <p style={{ fontSize: 14, color: "var(--ip-muted)", margin: 0 }}>
 Manage your organization profile, multi-tenant workspace identity, and subscription tier.
        </p>
      </div>

 {statusMsg && (
        <div style={{ background: "var(--ip-success-soft)", color: "var(--ip-success)", border: "1px solid var(--ip-success-soft)", padding: "12px 16px", borderRadius: 8, marginBottom: 24, fontSize: 14 }}>
 ✓ {statusMsg}
        </div>
 )}
 {errorMsg && (
        <div style={{ background: "var(--ip-error-soft)", color: "var(--ip-error)", border: "1px solid var(--ip-error-soft)", padding: "12px 16px", borderRadius: 8, marginBottom: 24, fontSize: 14 }}>
 {errorMsg}
        </div>
 )}

      <div style={{ display: "grid", gridTemplateColumns: "2fr 1fr", gap: 24 }}>
 {/* Left: General Settings */}
        <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: 24 }}>
          <h2 style={{ fontSize: 18, fontWeight: 600, color: "var(--ip-ink)", margin: "0 0 20px 0" }}>
 Workspace Profile
          </h2>
          <form onSubmit={handleSave} style={{ display: "flex", flexDirection: "column", gap: 18 }}>
            <div>
              <label style={{ display: "block", fontSize: 13, fontWeight: 600, color: "var(--ip-ink)", marginBottom: 6 }}>
 Organization Name
              </label>
              <input
 type="text"
 required
 value={name}
 onChange={(e) => setName(e.target.value)}
 style={{
 width: "100%",
 padding: "10px 14px",
 border: "1px solid var(--ip-line-strong)",
 borderRadius: 8,
 fontSize: 14,
 boxSizing: "border-box",
 }}
              />
            </div>

            <div>
              <label style={{ display: "block", fontSize: 13, fontWeight: 600, color: "var(--ip-ink)", marginBottom: 6 }}>
 Workspace Slug / URL Identifier
              </label>
              <input
 type="text"
 disabled
 value={orgData?.slug || ""}
 style={{
 width: "100%",
 padding: "10px 14px",
 border: "1px solid var(--ip-line)",
 borderRadius: 8,
 fontSize: 14,
 color: "var(--ip-muted)",
 background: "var(--ip-paper)",
 boxSizing: "border-box",
 }}
              />
              <span style={{ fontSize: 12, color: "var(--ip-muted)", marginTop: 4, display: "block" }}>
 Tenant identifier used for public booking links and API routing.
              </span>
            </div>

            <div>
              <label style={{ display: "block", fontSize: 13, fontWeight: 600, color: "var(--ip-ink)", marginBottom: 6 }}>
 Corporate Domain
              </label>
              <input
 type="text"
 value={domain}
 onChange={(e) => setDomain(e.target.value)}
 placeholder="e.g. cyberdyne.com"
 style={{
 width: "100%",
 padding: "10px 14px",
 border: "1px solid var(--ip-line-strong)",
 borderRadius: 8,
 fontSize: 14,
 boxSizing: "border-box",
 }}
              />
            </div>

            <button
 type="submit"
 disabled={saving}
 style={{
 alignSelf: "flex-start",
 padding: "10px 20px",
 background: saving ? "#94a3b8" : "#4f46e5",
 color: "#ffffff",
 border: "none",
 borderRadius: 8,
 fontSize: 14,
 fontWeight: 600,
 cursor: saving ? "not-allowed" : "pointer",
 marginTop: 8,
 }}
 >
 {saving ? "Saving..." : "Save Changes"}
            </button>
          </form>
        </div>

 {/* Right: Subscription & Tier */}
        <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
          <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: 24 }}>
            <h3 style={{ fontSize: 16, fontWeight: 600, color: "var(--ip-ink)", margin: "0 0 12px 0" }}>
 Current Subscription
            </h3>
            <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 16 }}>
              <span style={{
 background: "var(--ip-primary-soft)",
 color: "var(--ip-primary)",
 padding: "4px 12px",
 borderRadius: 999,
 fontSize: 12,
 fontWeight: 700,
 textTransform: "uppercase",
 }}>
 {orgData?.plan || "Pro"}
              </span>
              <span style={{ fontSize: 13, color: "var(--ip-success)", fontWeight: 600 }}>Active</span>
            </div>
            <ul style={{ margin: 0, padding: "0 0 0 18px", fontSize: 13, color: "var(--ip-muted)", lineHeight: 1.8 }}>
              <li>Unlimited Leads & Contacts</li>
              <li>Autonomous AI Intelligence Agents</li>
              <li>Google Meet & MS Teams Integration</li>
              <li>Multi-Sheet Excel Deduplication</li>
              <li>Enterprise Zoho CRM v8 Sync</li>
            </ul>
          </div>

          <div style={{ background: "var(--ip-paper)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: 20 }}>
            <h4 style={{ fontSize: 14, fontWeight: 600, color: "var(--ip-ink)", margin: "0 0 8px 0" }}>
 Tenant Boundary
            </h4>
            <p style={{ fontSize: 12, color: "var(--ip-muted)", margin: 0, lineHeight: 1.5 }}>
 All leads, campaigns, credentials, and meeting recordings are strictly isolated under Organization ID <code>{orgData?.id?.slice(0, 8)}...</code>.
            </p>
          </div>
        </div>
      </div>

      {/* Enterprise SaaS Administration: Hierarchy, Security Policies, White-Label & Export */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: 20, marginTop: 28 }}>
        <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: 20 }}>
          <h3 style={{ fontSize: 15, fontWeight: 600, margin: "0 0 10px 0" }}>Organization Hierarchy</h3>
          <div style={{ display: "flex", gap: 8, marginBottom: 12 }}>
            <input
              type="text"
              value={newUnitName}
              onChange={(e) => setNewUnitName(e.target.value)}
              placeholder="Branch or department name..."
              style={{ flex: 1, padding: "7px 10px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 13 }}
            />
            <button
              type="button"
              onClick={async () => {
                if (!newUnitName.trim()) return;
                const res = await fetchWithAuth(`${API_BASE}/admin/org-units`, {
                  method: "POST",
                  headers: { "Content-Type": "application/json" },
                  body: JSON.stringify({ name: newUnitName.trim(), unit_type: "department" }),
                });
                if (res.ok) {
                  const created = await res.json();
                  setOrgUnits((prev) => [...prev, created]);
                  setNewUnitName("");
                }
              }}
              style={{ padding: "7px 12px", borderRadius: 6, background: "var(--ip-primary)", color: "var(--ip-on-primary)", border: "none", fontSize: 13, fontWeight: 600, cursor: "pointer" }}
            >
              Add
            </button>
          </div>
          <ul style={{ margin: 0, padding: "0 0 0 18px", fontSize: 13, color: "var(--ip-muted)" }}>
            {orgUnits.map((u) => <li key={u.id}>{u.name} ({u.unit_type})</li>)}
            {orgUnits.length === 0 && <li style={{ color: "var(--ip-faint)" }}>No branches or departments added yet.</li>}
          </ul>
        </div>

        <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: 20 }}>
          <h3 style={{ fontSize: 15, fontWeight: 600, margin: "0 0 10px 0" }}>Authentication & White-Label</h3>
          <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13, marginBottom: 8 }}>
            <input type="checkbox" checked={mfaRequired} onChange={(e) => setMfaRequired(e.target.checked)} />
            Require MFA for all members
          </label>
          <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13, marginBottom: 12 }}>
            <input type="checkbox" checked={ssoEnforced} onChange={(e) => setSsoEnforced(e.target.checked)} />
            Enforce SAML/OIDC SSO
          </label>
          <input
            type="text"
            value={customDomain}
            onChange={(e) => setCustomDomain(e.target.value)}
            placeholder="Custom portal domain (e.g. crm.acme.com)"
            style={{ width: "100%", padding: "7px 10px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 13, marginBottom: 10 }}
          />
          <div style={{ display: "flex", gap: 8 }}>
            <button
              type="button"
              onClick={async () => {
                await fetchWithAuth(`${API_BASE}/admin/security-policy`, {
                  method: "PUT",
                  headers: { "Content-Type": "application/json" },
                  body: JSON.stringify({ mfa_required: mfaRequired, sso_enforced: ssoEnforced }),
                });
                await fetchWithAuth(`${API_BASE}/admin/white-label`, {
                  method: "PUT",
                  headers: { "Content-Type": "application/json" },
                  body: JSON.stringify({ custom_domain: customDomain || null, primary_color: primaryColor }),
                });
                setStatusMsg("Security policy & white-label configuration saved.");
              }}
              style={{ padding: "7px 12px", borderRadius: 6, background: "#0f172a", color: "#fff", border: "none", fontSize: 13, fontWeight: 600, cursor: "pointer" }}
            >
              Save Policies
            </button>
            <button
              type="button"
              onClick={async () => {
                const res = await fetchWithAuth(`${API_BASE}/admin/data/export`);
                if (res.ok) {
                  const blob = new Blob([JSON.stringify(await res.json(), null, 2)], { type: "application/json" });
                  const url = URL.createObjectURL(blob);
                  const a = document.createElement("a");
                  a.href = url;
                  a.download = "tenant-data-export.json";
                  a.click();
                }
              }}
              style={{ padding: "7px 12px", borderRadius: 6, background: "var(--ip-surface)", color: "var(--ip-ink)", border: "1px solid var(--ip-line-strong)", fontSize: 13, fontWeight: 600, cursor: "pointer" }}
            >
              Export Data
            </button>
            <button
              type="button"
              onClick={async () => {
                const res = await fetchWithAuth(`${API_BASE}/api/crm/leads/export.xlsx`);
                if (res.ok) {
                  const blob = await res.blob();
                  const url = URL.createObjectURL(blob);
                  const a = document.createElement("a");
                  a.href = url;
                  a.download = `insightpilots-leads-${new Date().toISOString().slice(0, 10)}.xlsx`;
                  a.click();
                  URL.revokeObjectURL(url);
                }
              }}
              style={{ padding: "7px 12px", borderRadius: 6, background: "var(--ip-surface)", color: "var(--ip-ink)", border: "1px solid var(--ip-line-strong)", fontSize: 13, fontWeight: 600, cursor: "pointer" }}
            >
              Export Leads (Excel)
            </button>
          </div>
        </div>
      </div>
    </div>
 );
}
