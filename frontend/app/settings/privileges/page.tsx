"use client";

import React, { Suspense, useEffect, useState, useMemo } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useAuth } from "../../../lib/auth-context";
import UiIcon from "../../../components/ui-icon";

interface PermissionItem {
 key: string;
 label: string;
 description: string;
 level: "read" | "write" | "admin" | "destructive";
}

interface ModuleItem {
 id: string;
 name: string;
 icon: string;
 description: string;
 permissions: PermissionItem[];
}

interface RolePresetItem {
 title: string;
 badge_color: string;
 badge_bg: string;
 description: string;
 data_scope: string;
 permissions: Record<string, boolean>;
}

interface DataScopeItem {
 id: string;
 name: string;
 icon: string;
 badge: string;
 description: string;
}

interface MatrixData {
 modules: ModuleItem[];
 role_presets: Record<string, RolePresetItem>;
 data_scopes: DataScopeItem[];
 total_privileges: number;
}

interface TeamMember {
 id: string;
 user_id: string;
 email: string;
 full_name: string;
 role: string;
 status: string;
 data_scope: string;
 permissions: Record<string, boolean>;
 joined_at: string;
}

function PrivilegeManagementContent() {
 const { fetchWithAuth, organization, user: currentUser } = useAuth();
 const searchParams = useSearchParams();

 const [loading, setLoading] = useState(true);
 const [matrix, setMatrix] = useState<MatrixData | null>(null);
 const [members, setMembers] = useState<TeamMember[]>([]);
 const [selectedMemberId, setSelectedMemberId] = useState<string>("");
 const [memberSearch, setMemberSearch] = useState<string>("");
 const [permSearch, setPermSearch] = useState<string>("");

  // Working state for active member
 const [activeRole, setActiveRole] = useState<string>("rep");
 const [activeScope, setActiveScope] = useState<string>("org_wide");
 const [activePerms, setActivePerms] = useState<Record<string, boolean>>({});

 const [saving, setSaving] = useState(false);
 const [statusMsg, setStatusMsg] = useState<{ type: "success" | "error"; text: string } | null>(null);

  // Load initial data
 useEffect(() => {
 async function loadData() {
 setLoading(true);
 try {
 const [matrixRes, membersRes] = await Promise.all([
 fetchWithAuth("/organizations/permissions/matrix"),
 fetchWithAuth("/organizations/members"),
 ]);

 if (matrixRes.ok && membersRes.ok) {
 const matrixData: MatrixData = await matrixRes.json();
 const membersData: TeamMember[] = await membersRes.json();
 setMatrix(matrixData);
 setMembers(membersData);

          // Select member from URL param or default to first member
 const paramId = searchParams.get("memberId");
 const target = membersData.find((m) => m.id === paramId) || membersData[0];
 if (target) {
 selectMember(target, matrixData);
 }
 } else {
 setStatusMsg({ type: "error", text: "Failed to initialize central RBAC privileges matrix." });
 }
 } catch {
 setStatusMsg({ type: "error", text: "Network error loading permissions data." });
 } finally {
 setLoading(false);
 }
 }
 loadData();
 }, [searchParams]);

  // Handle switching active member
 const selectMember = (member: TeamMember, mData?: MatrixData) => {
 setSelectedMemberId(member.id);
 setActiveRole(member.role || "rep");
 setActiveScope(member.data_scope || "org_wide");

 const currentMatrix = mData || matrix;
 const basePreset = currentMatrix?.role_presets[member.role]?.permissions || {};
    // Merge baseline with stored explicit permissions
 const merged: Record<string, boolean> = { ...basePreset, ...(member.permissions || {}) };
 setActivePerms(merged);
 setStatusMsg(null);
 };

 const activeMember = useMemo(() => {
 return members.find((m) => m.id === selectedMemberId) || null;
 }, [members, selectedMemberId]);

  // Apply Role Preset Baseline
 const handleApplyPreset = (presetKey: string) => {
 if (!matrix) return;
 const preset = matrix.role_presets[presetKey];
 if (!preset) return;

 setActiveRole(presetKey);
 setActiveScope(preset.data_scope);
 setActivePerms({ ...preset.permissions });
 setStatusMsg({
 type: "success",
 text: `Applied "${preset.title}" preset baseline: ${Object.values(preset.permissions).filter(Boolean).length} privileges configured.`,
 });
 };

  // Toggle individual permission
 const handleTogglePerm = (key: string) => {
 setActivePerms((prev) => {
 const nextVal = !prev[key];
 return { ...prev, [key]: nextVal };
 });
    // If not matching preset anymore, flag role as custom
 if (activeRole !== "custom" && activeRole !== "owner") {
 setActiveRole("custom");
 }
 };

  // Bulk actions
 const handleGrantAll = () => {
 if (!matrix) return;
 const allTrue: Record<string, boolean> = {};
 for (const mod of matrix.modules) {
 for (const p of mod.permissions) {
 allTrue[p.key] = true;
 }
 }
 setActivePerms(allTrue);
 setActiveRole("custom");
 setStatusMsg({ type: "success", text: "All 35 module capabilities granted." });
 };

 const handleRevokeAll = () => {
 if (!matrix) return;
 const readOnlyPreset = matrix.role_presets["read_only"]?.permissions || {};
 setActivePerms({ ...readOnlyPreset });
 setActiveRole("read_only");
 setStatusMsg({ type: "success", text: "Revoked write and admin privileges. Switched to Read-Only Auditor baseline." });
 };

  // Save changes to backend
 const handleSaveChanges = async () => {
 if (!activeMember) return;
 setSaving(true);
 setStatusMsg(null);

 try {
 const payload = {
 role: activeRole,
 data_scope: activeScope,
 permissions: activePerms,
 };

 const res = await fetchWithAuth(`/organizations/members/${activeMember.id}/permissions`, {
 method: "PUT",
 headers: { "Content-Type": "application/json" },
 body: JSON.stringify(payload),
 });

 if (res.ok) {
 const updated = await res.json();
        // Update local state list
 setMembers((prev) =>
 prev.map((m) =>
 m.id === activeMember.id
 ? {
 ...m,
 role: updated.role,
 data_scope: updated.data_scope,
 permissions: updated.permissions,
 }
 : m
 )
 );
 setStatusMsg({
 type: "success",
 text: `Privileges for ${activeMember.full_name} (${activeMember.email}) saved successfully. ${updated.granted_count} of ${updated.total_count} capabilities active.`,
 });
 } else {
 const err = await res.json();
 setStatusMsg({ type: "error", text: err.detail || "Failed to save user privileges." });
 }
 } catch {
 setStatusMsg({ type: "error", text: "Network error saving privileges." });
 } finally {
 setSaving(false);
 }
 };

  // Filtered members list
 const filteredMembers = useMemo(() => {
 if (!memberSearch.trim()) return members;
 const q = memberSearch.toLowerCase();
 return members.filter(
 (m) => m.full_name.toLowerCase().includes(q) || m.email.toLowerCase().includes(q) || m.role.toLowerCase().includes(q)
 );
 }, [members, memberSearch]);

  // Filtered modules and permissions
 const filteredModules = useMemo(() => {
 if (!matrix) return [];
 if (!permSearch.trim()) return matrix.modules;
 const q = permSearch.toLowerCase();
 return matrix.modules
 .map((mod) => {
 const matchedPerms = mod.permissions.filter(
 (p) =>
 p.label.toLowerCase().includes(q) ||
 p.key.toLowerCase().includes(q) ||
 p.description.toLowerCase().includes(q) ||
 mod.name.toLowerCase().includes(q)
 );
 return { ...mod, permissions: matchedPerms };
 })
 .filter((mod) => mod.permissions.length > 0);
 }, [matrix, permSearch]);

  // Compute stats
 const grantedCount = useMemo(() => {
 return Object.values(activePerms).filter(Boolean).length;
 }, [activePerms]);

 const totalCount = matrix?.total_privileges || 35;
 const grantedPct = Math.round((grantedCount / totalCount) * 100);

 if (loading) {
 return (
      <div style={{ maxWidth: 1220, margin: "0 auto", padding: "64px 24px", textAlign: "center" }}>
        <div style={{ fontSize: 36, marginBottom: 16 }}><UiIcon name="shield" size={16} /></div>
        <h2 style={{ fontSize: 20, fontWeight: 700, color: "var(--ip-ink)" }}>Loading Central Access Control Mesh...</h2>
        <p style={{ color: "var(--ip-muted)", fontSize: 14 }}>Connecting role hierarchy, tenant data scopes &amp; privilege matrix.</p>
      </div>
 );
 }

 return (
    <div style={{ maxWidth: 1220, margin: "0 auto", padding: "32px 24px 100px 24px" }}>
 {/* =========================================================================
 HERO BANNER & HEADER
 ========================================================================= */}
      <div
 style={{
 background: "#183C49",
 borderRadius: 16,
 padding: "28px 32px",
 color: "#ffffff",
 marginBottom: 28,
 boxShadow: "0 10px 25px -5px rgba(15, 23, 42, 0.3)",
 position: "relative",
 overflow: "hidden",
 }}
 >
        <div
 style={{
 position: "absolute",
 top: -40,
 right: -40,
 width: 220,
 height: 220,
 borderRadius: "50%",
 background: "radial-gradient(circle, rgba(99, 102, 241, 0.3) 0%, transparent 70%)",
 filter: "blur(30px)",
 pointerEvents: "none",
 }}
        />

        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 20, position: "relative", zIndex: 2 }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 8 }}>
              <div
 style={{
 width: 38,
 height: 38,
 borderRadius: 10,
 background: "linear-gradient(135deg, #4f46e5 0%, #a855f7 100%)",
 display: "flex",
 alignItems: "center",
 justifyContent: "center",
 fontSize: 20,
 boxShadow: "0 4px 12px rgba(79, 70, 229, 0.4)",
 }}
 ><UiIcon name="shield" size={16} /></div>
              <h1 style={{ fontSize: 24, fontWeight: 800, color: "#ffffff", margin: 0, letterSpacing: "-0.02em" }}>
 Central Access Control &amp; Privilege Allocation Hub
              </h1>
              <span
 style={{
 display: "inline-flex",
 alignItems: "center",
 gap: 6,
 padding: "3px 10px",
 borderRadius: 999,
 background: "rgba(16, 185, 129, 0.15)",
 border: "1px solid rgba(16, 185, 129, 0.4)",
 color: "#34d399",
 fontSize: 11.5,
 fontWeight: 700,
 }}
 >
 ● 35 Granular Capabilities
              </span>
            </div>
            <p style={{ fontSize: 14, color: "#cbd5e1", margin: 0, maxWidth: 820, lineHeight: 1.5 }}>
 Enterprise Role-Based Access Control (RBAC): Configure module authorization, data visibility boundaries, and live execution permissions for every member in{" "}
              <strong>{organization?.name || "your organization"}</strong>.
            </p>
          </div>

          <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
            <Link
 href="/settings/team"
 style={{
 display: "inline-flex",
 alignItems: "center",
 gap: 6,
 padding: "8px 16px",
 background: "rgba(255, 255, 255, 0.1)",
 color: "#ffffff",
 border: "1px solid rgba(255, 255, 255, 0.2)",
 borderRadius: 8,
 fontSize: 12.5,
 fontWeight: 650,
 textDecoration: "none",
 backdropFilter: "blur(8px)",
 }}
 >
              <span><UiIcon name="users" size={16} /></span> View Team Roster
            </Link>
          </div>
        </div>
      </div>

 {/* Notifications */}
 {statusMsg && (
        <div
 style={{
 padding: "12px 18px",
 borderRadius: 8,
 marginBottom: 24,
 fontSize: 13.5,
 fontWeight: 600,
 display: "flex",
 justifyContent: "space-between",
 alignItems: "center",
 background: statusMsg.type === "success" ? "#f0fdf4" : "#fef2f2",
 color: statusMsg.type === "success" ? "#166534" : "#991b1b",
 border: `1px solid ${statusMsg.type === "success" ? "#bbf7d0" : "#fecaca"}`,
 }}
 >
          <span> {statusMsg.text}</span>
          <button
 onClick={() => setStatusMsg(null)}
 style={{ background: "none", border: "none", cursor: "pointer", color: "inherit", fontSize: 16 }}
 >
 ✕
          </button>
        </div>
 )}

 {/* =========================================================================
 USER SELECTION ROSTER STRIP
 ========================================================================= */}
      <div
 style={{
 background: "var(--ip-surface)",
 border: "1px solid var(--ip-line)",
 borderRadius: 16,
 padding: "20px 24px",
 marginBottom: 28,
 boxShadow: "0 1px 3px rgba(15, 23, 42, 0.04)",
 }}
 >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14, flexWrap: "wrap", gap: 12 }}>
          <div>
            <span style={{ fontSize: 11, fontWeight: 800, color: "var(--ip-primary)", textTransform: "uppercase", letterSpacing: "0.08em" }}>
 STEP 1: SELECT TEAM MEMBER
            </span>
            <h3 style={{ fontSize: 16, fontWeight: 700, color: "var(--ip-ink)", margin: "2px 0 0 0" }}>
 Organization Roster ({members.length} Users)
            </h3>
          </div>
          <div style={{ width: 260 }}>
            <input
 type="text"
 placeholder="Filter members by name/email..."
 value={memberSearch}
 onChange={(e) => setMemberSearch(e.target.value)}
 style={{
 width: "100%",
 padding: "7px 12px",
 fontSize: 12.5,
 border: "1px solid var(--ip-line-strong)",
 borderRadius: 8,
 background: "var(--ip-paper)",
 color: "var(--ip-ink)",
 }}
            />
          </div>
        </div>

 {/* Member Cards Carousel */}
        <div
 style={{
 display: "grid",
 gridTemplateColumns: "repeat(auto-fill, minmax(220px, 1fr))",
 gap: 12,
 maxHeight: 240,
 overflowY: "auto",
 paddingRight: 4,
 }}
 >
 {filteredMembers.map((m) => {
 const isSelected = m.id === selectedMemberId;
 const presetMeta = matrix?.role_presets[m.role] || matrix?.role_presets["rep"];
 return (
              <div
 key={m.id}
 onClick={() => selectMember(m)}
 style={{
 background: isSelected ? "#eef2ff" : "#faf8f5",
 border: isSelected ? "2px solid #6366f1" : "1px solid #eae6df",
 borderRadius: 10,
 padding: "12px 14px",
 cursor: "pointer",
 transition: "all 0.15s ease",
 boxShadow: isSelected ? "0 4px 12px rgba(99, 102, 241, 0.15)" : "none",
 }}
 >
                <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 8 }}>
                  <div
 style={{
 width: 32,
 height: 32,
 borderRadius: "50%",
 background: isSelected ? "#4f46e5" : "#cbd5e1",
 color: "#ffffff",
 display: "flex",
 alignItems: "center",
 justifyContent: "center",
 fontWeight: 700,
 fontSize: 13,
 }}
 >
 {m.full_name ? m.full_name.charAt(0).toUpperCase() : "U"}
                  </div>
                  <div style={{ minWidth: 0, flex: 1 }}>
                    <strong style={{ fontSize: 13, color: "var(--ip-ink)", display: "block", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
 {m.full_name || m.email}
                    </strong>
                    <span style={{ fontSize: 11, color: "var(--ip-muted)", display: "block", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
 {m.email}
                    </span>
                  </div>
                </div>

                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6 }}>
                  <span
 style={{
 fontSize: 10,
 fontWeight: 700,
 padding: "2px 6px",
 borderRadius: 4,
 textTransform: "uppercase",
 background: presetMeta?.badge_bg || "#f1f5f9",
 color: presetMeta?.badge_color || "#334155",
 }}
 >
 {m.role}
                  </span>
                  <span style={{ fontSize: 10.5, color: "var(--ip-muted)" }}>
 {m.data_scope === "own_only" ? " Own" : m.data_scope === "team" ? " Team" : " Org"}
                  </span>
                </div>
              </div>
 );
 })}
        </div>
      </div>

 {activeMember && (
        <div style={{ display: "flex", flexDirection: "column", gap: 28 }}>
 {/* =========================================================================
 ACTIVE MEMBER OVERVIEW & PRIVILEGE PROGRESS HUD
 ========================================================================= */}
          <div
 style={{
 background: "var(--ip-surface)",
 border: "1px solid var(--ip-line)",
 borderRadius: 16,
 padding: "22px 26px",
 boxShadow: "0 2px 8px rgba(15, 23, 42, 0.04)",
 display: "flex",
 justifyContent: "space-between",
 alignItems: "center",
 flexWrap: "wrap",
 gap: 20,
 }}
 >
            <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
              <div
 style={{
 width: 52,
 height: 52,
 borderRadius: 14,
 background: "var(--ip-primary)",
 color: "var(--ip-on-primary)",
 display: "flex",
 alignItems: "center",
 justifyContent: "center",
 fontSize: 22,
 fontWeight: 800,
 boxShadow: "0 4px 12px rgba(79, 70, 229, 0.3)",
 }}
 >
 {activeMember.full_name ? activeMember.full_name.charAt(0).toUpperCase() : "U"}
              </div>
              <div>
                <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                  <h2 style={{ fontSize: 20, fontWeight: 800, color: "var(--ip-ink)", margin: 0 }}>
 {activeMember.full_name}
                  </h2>
                  <span style={{ fontSize: 11, fontWeight: 700, background: "var(--ip-success-soft)", color: "var(--ip-success)", padding: "2px 8px", borderRadius: 6 }}>
 ACTIVE MEMBER
                  </span>
 {activeMember.role === "owner" && (
                    <span style={{ fontSize: 11, fontWeight: 800, background: "var(--ip-primary-soft)", color: "var(--ip-primary)", padding: "2px 8px", borderRadius: 6 }}>
 ORG OWNER
                    </span>
 )}
                </div>
                <div style={{ fontSize: 13, color: "var(--ip-muted)", marginTop: 4 }}>
                  <span>{activeMember.email}</span> • <span>Joined: {new Date(activeMember.joined_at).toLocaleDateString()}</span> • Current Baseline:{" "}
                  <strong>{matrix?.role_presets[activeRole]?.title || activeRole.toUpperCase()}</strong>
                </div>
              </div>
            </div>

 {/* Privilege Counter HUD */}
            <div style={{ minWidth: 260 }}>
              <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12, fontWeight: 700, marginBottom: 6 }}>
                <span style={{ color: "var(--ip-ink)" }}>Active Privileges</span>
                <span style={{ color: "var(--ip-primary)" }}>
 {grantedCount} of {totalCount} Granted ({grantedPct}%)
                </span>
              </div>
              <div style={{ width: "100%", height: 10, borderRadius: 999, background: "var(--ip-surface-2)", overflow: "hidden" }}>
                <div
 style={{
 width: `${grantedPct}%`,
 height: "100%",
 borderRadius: 999,
 background: grantedPct > 75 ? "linear-gradient(90deg, #4f46e5, #10b981)" : "linear-gradient(90deg, #4f46e5, #f59e0b)",
 transition: "width 0.3s ease",
 }}
                />
              </div>
            </div>
          </div>

 {/* =========================================================================
 SECTION 1: ROLE PRESET BASELINES (1-CLICK CONFIG)
 ========================================================================= */}
          <div
 style={{
 background: "var(--ip-surface)",
 border: "1px solid var(--ip-line)",
 borderRadius: 16,
 padding: 24,
 boxShadow: "0 1px 3px rgba(15, 23, 42, 0.04)",
 }}
 >
            <div style={{ marginBottom: 16 }}>
              <span style={{ fontSize: 11, fontWeight: 800, color: "var(--ip-primary)", textTransform: "uppercase", letterSpacing: "0.08em" }}>
 STEP 2: CHOOSE BASELINE ROLE PRESET
              </span>
              <h3 style={{ fontSize: 16, fontWeight: 700, color: "var(--ip-ink)", margin: "2px 0 0 0" }}>
 1-Click Role Profiles (Sets Baseline Privileges &amp; Scope)
              </h3>
            </div>

            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: 12 }}>
 {matrix &&
 Object.entries(matrix.role_presets).map(([key, preset]) => {
 const isCurrentRole = activeRole === key;
 return (
                    <button
 key={key}
 type="button"
 onClick={() => handleApplyPreset(key)}
 style={{
 background: isCurrentRole ? "#faf5ff" : "#ffffff",
 border: isCurrentRole ? "2px solid #9333ea" : "1px solid #e2e8f0",
 borderRadius: 12,
 padding: 16,
 textAlign: "left",
 cursor: "pointer",
 transition: "all 0.15s ease",
 display: "flex",
 flexDirection: "column",
 justifyContent: "space-between",
 boxShadow: isCurrentRole ? "0 4px 12px rgba(147, 51, 234, 0.12)" : "none",
 }}
 >
                      <div>
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
                          <strong style={{ fontSize: 13.5, color: "var(--ip-ink)" }}>{preset.title.split("/")[0]}</strong>
 {isCurrentRole && <span style={{ fontSize: 12, color: "#9333ea" }}>✓ Active</span>}
                        </div>
                        <p style={{ fontSize: 11.5, color: "var(--ip-muted)", margin: 0, lineHeight: 1.4 }}>
 {preset.description}
                        </p>
                      </div>
                      <div style={{ marginTop: 12, paddingTop: 8, borderTop: "1px solid #f1f5f9", fontSize: 10.5, fontWeight: 700, color: "var(--ip-primary)" }}>
 {Object.values(preset.permissions).filter(Boolean).length} Capabilities
                      </div>
                    </button>
 );
 })}
            </div>
          </div>

 {/* =========================================================================
 SECTION 2: DATA VISIBILITY SCOPE (TENANT FIREWALL)
 ========================================================================= */}
          <div
 style={{
 background: "var(--ip-surface)",
 border: "1px solid var(--ip-line)",
 borderRadius: 16,
 padding: 24,
 boxShadow: "0 1px 3px rgba(15, 23, 42, 0.04)",
 }}
 >
            <div style={{ marginBottom: 16 }}>
              <span style={{ fontSize: 11, fontWeight: 800, color: "var(--ip-primary)", textTransform: "uppercase", letterSpacing: "0.08em" }}>
 STEP 3: DATA VISIBILITY BOUNDARY
              </span>
              <h3 style={{ fontSize: 16, fontWeight: 700, color: "var(--ip-ink)", margin: "2px 0 0 0" }}>
 Tenant Record Isolation Scope
              </h3>
            </div>

            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: 14 }}>
 {matrix?.data_scopes.map((scope) => {
 const isSelected = activeScope === scope.id;
 return (
                  <div
 key={scope.id}
 onClick={() => setActiveScope(scope.id)}
 style={{
 background: isSelected ? "#eef2ff" : "#faf8f5",
 border: isSelected ? "2px solid #4f46e5" : "1px solid #eae6df",
 borderRadius: 12,
 padding: 16,
 cursor: "pointer",
 transition: "all 0.15s ease",
 boxShadow: isSelected ? "0 4px 12px rgba(79, 70, 229, 0.1)" : "none",
 }}
 >
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
                      <strong style={{ fontSize: 14, color: "var(--ip-ink)" }}>{scope.name}</strong>
                      <span
 style={{
 fontSize: 10.5,
 fontWeight: 700,
 padding: "2px 6px",
 borderRadius: 4,
 background: isSelected ? "#4f46e5" : "#e2e8f0",
 color: isSelected ? "#ffffff" : "#475569",
 }}
 >
 {scope.badge}
                      </span>
                    </div>
                    <p style={{ fontSize: 12, color: "var(--ip-muted)", margin: 0, lineHeight: 1.45 }}>
 {scope.description}
                    </p>
                  </div>
 );
 })}
            </div>
          </div>

 {/* =========================================================================
 SECTION 3: GRANULAR PRIVILEGE ALLOCATION MATRIX
 ========================================================================= */}
          <div
 style={{
 background: "var(--ip-surface)",
 border: "1px solid var(--ip-line)",
 borderRadius: 16,
 padding: 26,
 boxShadow: "0 2px 8px rgba(15, 23, 42, 0.04)",
 }}
 >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 20, flexWrap: "wrap", gap: 14 }}>
              <div>
                <span style={{ fontSize: 11, fontWeight: 800, color: "var(--ip-primary)", textTransform: "uppercase", letterSpacing: "0.08em" }}>
 STEP 4: FINE-GRAINED CAPABILITY TOGGLES
                </span>
                <h3 style={{ fontSize: 18, fontWeight: 800, color: "var(--ip-ink)", margin: "2px 0 0 0" }}>
 Module Permissions Matrix (35 Capabilities)
                </h3>
              </div>

 {/* Action Toolbar */}
              <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                <input
 type="text"
 placeholder="Filter permissions (e.g. delete, whatsapp, maps)..."
 value={permSearch}
 onChange={(e) => setPermSearch(e.target.value)}
 style={{
 padding: "7px 12px",
 fontSize: 12.5,
 border: "1px solid var(--ip-line-strong)",
 borderRadius: 8,
 background: "var(--ip-paper)",
 color: "var(--ip-ink)",
 width: 250,
 }}
                />
                <button
 type="button"
 onClick={handleGrantAll}
 style={{
 padding: "7px 12px",
 background: "var(--ip-success-soft)",
 border: "1px solid var(--ip-success-soft)",
 color: "var(--ip-success)",
 borderRadius: 8,
 fontSize: 12,
 fontWeight: 700,
 cursor: "pointer",
 }}
 >
 ✓ Grant All (35)
                </button>
                <button
 type="button"
 onClick={handleRevokeAll}
 style={{
 padding: "7px 12px",
 background: "var(--ip-error-soft)",
 border: "1px solid var(--ip-error-soft)",
 color: "var(--ip-error)",
 borderRadius: 8,
 fontSize: 12,
 fontWeight: 700,
 cursor: "pointer",
 }}
 >
 ✕ Revoke (Read-Only)
                </button>
              </div>
            </div>

 {/* Modules Grid */}
            <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
 {filteredModules.map((mod) => (
                <div
 key={mod.id}
 style={{
 background: "var(--ip-paper)",
 border: "1px solid var(--ip-line)",
 borderRadius: 14,
 padding: "18px 20px",
 }}
 >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12, borderBottom: "1px solid var(--ip-line)", paddingBottom: 10 }}>
                    <div>
                      <strong style={{ fontSize: 15, color: "var(--ip-ink)" }}>{mod.name}</strong>
                      <span style={{ fontSize: 12, color: "var(--ip-muted)", marginLeft: 10 }}>{mod.description}</span>
                    </div>
                    <span style={{ fontSize: 11, fontWeight: 700, color: "var(--ip-primary)" }}>
 {mod.permissions.filter((p) => activePerms[p.key]).length} of {mod.permissions.length} Active
                    </span>
                  </div>

 {/* Capabilities List */}
                  <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))", gap: 10 }}>
 {mod.permissions.map((perm) => {
 const isGranted = Boolean(activePerms[perm.key]);
 return (
                        <div
 key={perm.key}
 onClick={() => handleTogglePerm(perm.key)}
 style={{
 background: "var(--ip-surface)",
 border: isGranted ? "1px solid #a5b4fc" : "1px solid #e2e8f0",
 borderRadius: 10,
 padding: "12px 14px",
 display: "flex",
 alignItems: "center",
 justifyContent: "space-between",
 gap: 12,
 cursor: "pointer",
 transition: "border-color 0.15s ease",
 }}
 >
                          <div style={{ minWidth: 0, flex: 1 }}>
                            <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 2 }}>
                              <strong style={{ fontSize: 13, color: isGranted ? "#0f172a" : "#475569" }}>
 {perm.label}
                              </strong>
                              <span
 style={{
 fontSize: 9.5,
 fontWeight: 800,
 textTransform: "uppercase",
 padding: "2px 6px",
 borderRadius: 4,
 background:
 perm.level === "destructive"
 ? "#fee2e2"
 : perm.level === "admin"
 ? "#fef3c7"
 : perm.level === "write"
 ? "#dcfce7"
 : "#e0f2fe",
 color:
 perm.level === "destructive"
 ? "#b91c1c"
 : perm.level === "admin"
 ? "#b45309"
 : perm.level === "write"
 ? "#15803d"
 : "#0369a1",
 }}
 >
 {perm.level}
                              </span>
                            </div>
                            <span style={{ fontSize: 11.5, color: "var(--ip-muted)", display: "block", lineHeight: 1.35 }}>
 {perm.description}
                            </span>
                          </div>

 {/* Toggle Switch */}
                          <div
 style={{
 width: 44,
 height: 24,
 borderRadius: 999,
 background: isGranted ? "#4f46e5" : "#cbd5e1",
 position: "relative",
 transition: "background 0.2s ease",
 flexShrink: 0,
 }}
 >
                          <div style={{ position: "absolute", top: 3, left: isGranted ? 23 : 3, width: 18, height: 18, borderRadius: "50%", background: "var(--ip-surface)", transition: "left 0.2s ease", boxShadow: "0 1px 3px rgba(0,0,0,0.2)" }} />
                        </div>
                      </div>
 );
 })}
                  </div>
                </div>
 ))}
            </div>
          </div>
        </div>
 )}

 {/* =========================================================================
 STICKY SAVE ACTION BAR
 ========================================================================= */}
 {activeMember && (
        <div
 style={{
 position: "fixed",
 bottom: 20,
 left: "50%",
 transform: "translateX(-50%)",
 background: "#0f172a",
 color: "#ffffff",
 borderRadius: 14,
 padding: "14px 24px",
 display: "flex",
 alignItems: "center",
 justifyContent: "space-between",
 gap: 24,
 boxShadow: "0 20px 40px -10px rgba(15, 23, 42, 0.4)",
 zIndex: 100,
 maxWidth: 860,
 width: "calc(100% - 48px)",
 border: "1px solid rgba(255, 255, 255, 0.15)",
 }}
 >
          <div>
            <div style={{ fontSize: 13, fontWeight: 700, color: "#ffffff" }}>
 Allocating Privileges for: <span style={{ color: "#818cf8" }}>{activeMember.full_name}</span> ({activeMember.email})
            </div>
            <div style={{ fontSize: 11.5, color: "var(--ip-faint)", marginTop: 2 }}>
 Baseline: <strong>{activeRole.toUpperCase()}</strong> • Scope: <strong>{activeScope.toUpperCase()}</strong> •{" "}
 {grantedCount} of {totalCount} Active
            </div>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <button
 type="button"
 onClick={() => selectMember(activeMember)}
 style={{
 padding: "8px 14px",
 borderRadius: 8,
 background: "rgba(255, 255, 255, 0.1)",
 color: "#cbd5e1",
 border: "1px solid rgba(255, 255, 255, 0.2)",
 fontSize: 12.5,
 fontWeight: 650,
 cursor: "pointer",
 }}
 >
 Reset
            </button>
            <button
 type="button"
 disabled={saving}
 onClick={handleSaveChanges}
 style={{
 padding: "9px 20px",
 borderRadius: 8,
 background: "var(--ip-primary)",
 color: "var(--ip-on-primary)",
 border: "none",
 fontSize: 13,
 fontWeight: 750,
 cursor: saving ? "not-allowed" : "pointer",
 boxShadow: "0 4px 12px rgba(79, 70, 229, 0.4)",
 display: "inline-flex",
 alignItems: "center",
 gap: 8,
 }}
 >
              <span>{saving ? "Saving..." : " Save User Privileges"}</span>
            </button>
          </div>
        </div>
 )}
    </div>
 );
}

export default function PrivilegeManagementPage() {
 return (
    <Suspense fallback={<div style={{ padding: 40, color: "var(--ip-muted)" }}>Loading Access Control Hub...</div>}>
      <PrivilegeManagementContent />
    </Suspense>
 );
}
