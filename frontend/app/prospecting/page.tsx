"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useAuth } from "../../lib/auth-context";
import { getApiBase } from "../../lib/api-config";
import UiIcon from "../../components/ui-icon";

// --- Types ---
interface EnrichedPerson {
 name: string;
 title: string;
 email?: string | null;
 phone?: string | null;
 linkedin_url?: string | null;
 seniority: string;
 source: string;
 confidence: number;
}

interface MapsPlaceLead {
 place_id: string;
 name: string;
 formatted_address: string;
 locality?: string | null;
 city?: string | null;
 state?: string | null;
 postal_code?: string | null;
 rating?: number | null;
 user_ratings_total?: number | null;
 phone_number?: string | null;
 website?: string | null;
 domain?: string | null;
 business_status: string;
 types: string[];
 lat?: number | null;
 lng?: number | null;
 enriched_people: EnrichedPerson[];
 verified_gstin?: string | null;
 annual_revenue_estimate?: string | null;
}

interface ApolloPersonLead {
 id: string;
 name: string;
 first_name?: string | null;
 last_name?: string | null;
 title: string;
 seniority: string;
 department: string;
 organization_name: string;
 organization_domain?: string | null;
 email?: string | null;
 email_status: string;
 phone_numbers: string[];
 linkedin_url?: string | null;
 city?: string | null;
 state?: string | null;
 country?: string | null;
 annual_revenue?: string | null;
 employee_count?: number | null;
}

export default function ProspectingHubPage() {
 const { fetchWithAuth } = useAuth();
 const [activeTab, setActiveTab] = useState<"maps" | "apollo">("maps");

  // Google Maps State
 const [mapsQuery, setMapsQuery] = useState("");
 const [mapsLocation, setMapsLocation] = useState("");
 const [mapsRadius, setMapsRadius] = useState(25);
 const [mapsResults, setMapsResults] = useState<MapsPlaceLead[]>([]);
 const [selectedPlaceIds, setSelectedPlaceIds] = useState<string[]>([]);
 const [mapsLoading, setMapsLoading] = useState(false);

  // Apollo State
 const [apolloDomain, setApolloDomain] = useState("");
 const [apolloCompany, setApolloCompany] = useState("");
 const [apolloResults, setApolloResults] = useState<ApolloPersonLead[]>([]);
 const [apolloLoading, setApolloLoading] = useState(false);

  // Import Status Feedback
 const [importing, setImporting] = useState(false);
 const [importSuccessMsg, setImportSuccessMsg] = useState<string | null>(null);
 const [searchError, setSearchError] = useState<string | null>(null);
 const [icpProduct, setIcpProduct] = useState("");
 const [icpDesc, setIcpDesc] = useState("");
 const [icpMatches, setIcpMatches] = useState<{ lead_id: string; company_name: string; fit_score: number; fit_reasons: string[] }[]>([]);
 const [monitors, setMonitors] = useState<{ id: string; domain: string; is_active: boolean }[]>([]);
 const [monitorDomain, setMonitorDomain] = useState("");

 const API_BASE = getApiBase();

 const describeError = async (res: Response) => {
 try {
 const body = await res.json();
 return body.detail || `Request failed (${res.status}).`;
 } catch {
 return `Request failed (${res.status}).`;
 }
 };

 const handleMapsSearch = async (loc?: string, q?: string) => {
 setMapsLoading(true);
 setImportSuccessMsg(null);
 setSearchError(null);
 try {
 const res = await fetchWithAuth("/api/prospecting/maps/search", {
 method: "POST",
 headers: { "Content-Type": "application/json" },
 body: JSON.stringify({
 query: (q ?? mapsQuery).trim(),
 location: (loc ?? mapsLocation).trim(),
 radius_km: mapsRadius,
 }),
 });
 if (!res.ok) {
 setSearchError(await describeError(res));
 return;
 }
 const data = await res.json();
 setMapsResults(data);
 setSelectedPlaceIds(data.map((p: MapsPlaceLead) => p.place_id));
 } catch (err) {
 console.error("Maps search failed:", err);
 setSearchError("Google Maps search could not be completed.");
 } finally {
 setMapsLoading(false);
 }
 };

 const handleApolloSearch = async () => {
 setApolloLoading(true);
 setImportSuccessMsg(null);
 setSearchError(null);
 setApolloResults([]);
 try {
 const res = await fetchWithAuth("/api/prospecting/apollo/search", {
 method: "POST",
 headers: { "Content-Type": "application/json" },
 body: JSON.stringify({
 titles: ["founder", "ceo", "vp", "director", "managing director"],
 domain: apolloDomain.trim() || undefined,
 company_name: apolloCompany.trim() || undefined,
 }),
 });
 if (!res.ok) {
 setSearchError(await describeError(res));
 return;
 }
 const data = await res.json();
 setApolloResults(data);
 } catch (err) {
 console.error("Apollo search failed:", err);
 setSearchError("Apollo search could not be completed.");
 } finally {
 setApolloLoading(false);
 }
 };

  // 1-click import to InsightPilots CRM
 const handleImportSelectedMapsLeads = async () => {
 const toImport = mapsResults.filter((p) => selectedPlaceIds.includes(p.place_id));
 if (toImport.length === 0) return;

 setImporting(true);
 try {
 const payload = {
 prospects: toImport.map((p) => {
 const person = p.enriched_people[0];
 return {
                 company_name: p.name,
                domain: p.domain,
                industry: p.types[0] ? p.types[0].replace(/_/g, " ") : undefined,
                location: p.formatted_address,
                phone: p.phone_number,
                key_person_name: person?.name,
                key_person_title: person?.title,
                key_person_phone: person?.phone,
                key_person_email: person?.email,
                source: "google_maps",
                source_detail: `Google Places: ${mapsLocation} (${mapsRadius}km)`,
                extra_metadata: {
                  place_id: p.place_id,
                  rating: p.rating,
                  reviews_count: p.user_ratings_total,
                  lat: p.lat,
                  lng: p.lng,
                },
 };
 }),
 target_lifecycle: "lead",
 };

 const res = await fetchWithAuth("/api/prospecting/import", {
 method: "POST",
 headers: { "Content-Type": "application/json" },
 body: JSON.stringify(payload),
 });

 if (res.ok) {
 const result = await res.json();
         setImportSuccessMsg(`Imported ${result.created_leads} companies and ${result.created_contacts} contacts into the CRM.`);
 }
 } catch (err) {
 console.error("Import failed:", err);
 } finally {
 setImporting(false);
 }
 };

 const handleImportSingleApolloPerson = async (p: ApolloPersonLead) => {
 setImporting(true);
 try {
 const payload = {
 prospects: [
 {
                 company_name: p.organization_name,
                domain: p.organization_domain,
                industry: p.department || undefined,
                location: [p.city, p.country].filter(Boolean).join(", ") || undefined,
                revenue: p.annual_revenue || undefined,
                phone: p.phone_numbers[0] || undefined,
                email: p.email || undefined,
                key_person_name: p.name,
                key_person_title: p.title || undefined,
                key_person_phone: p.phone_numbers[0] || undefined,
                key_person_email: p.email || undefined,
                source: "apollo_intelligence",
                source_detail: "Apollo people search",
 extra_metadata: {
 apollo_id: p.id,
 seniority: p.seniority,
 linkedin_url: p.linkedin_url,
 employee_count: p.employee_count,
 },
 },
 ],
 target_lifecycle: "lead",
 };

 const res = await fetchWithAuth("/api/prospecting/import", {
 method: "POST",
 headers: { "Content-Type": "application/json" },
 body: JSON.stringify(payload),
 });

 if (res.ok) {
         setImportSuccessMsg(`Imported ${p.name}${p.organization_name ? ` (${p.organization_name})` : ""} into the CRM.`);
 }
 } catch (err) {
 console.error("Single Apollo import failed:", err);
 } finally {
 setImporting(false);
 }
 };

 const togglePlaceSelect = (id: string) => {
 setSelectedPlaceIds((prev) => (prev.includes(id) ? prev.filter((p) => p !== id) : [...prev, id]));
 };

 return (
    <div style={{ maxWidth: 1200, margin: "0 auto", padding: "32px 24px" }}>
      <header className="explorer-discovery-header">
        <div>
          <h1>Prospecting</h1>
          <p>Discover companies with Google Places and find decision-makers with Apollo.</p>
        </div>
        <Link href="/crm" className="secondary button-link"><UiIcon name="briefcase" size={16} /> Open CRM Pipeline</Link>
      </header>

 {/* Import Notification Banner */}
 {importSuccessMsg && (
        <div
 style={{
 background: "var(--ip-success-soft)",
 border: "1.5px solid #86efac",
 color: "var(--ip-success)",
 padding: "14px 20px",
 borderRadius: 10,
 marginBottom: 24,
 display: "flex",
 justifyContent: "space-between",
 alignItems: "center",
 boxShadow: "0 2px 6px rgba(22, 101, 52, 0.08)",
 }}
 >
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            
            <span style={{ fontSize: 13.5, fontWeight: 700 }}>{importSuccessMsg}</span>
          </div>
          <button
 type="button"
 onClick={() => setImportSuccessMsg(null)}
 style={{ background: "none", border: "none", color: "var(--ip-success)", fontSize: 16, cursor: "pointer" }}
 >
 ✕
          </button>
                </div>
      )}

      {searchError && (
        <div
          style={{
            background: "var(--ip-error-soft)",
            border: "1.5px solid var(--ip-error-soft)",
            color: "var(--ip-error)",
            padding: "14px 20px",
            borderRadius: 10,
            marginBottom: 24,
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
          }}
        >
          <span style={{ fontSize: 13.5, fontWeight: 600 }}>{searchError}</span>
          <button
            type="button"
            onClick={() => setSearchError(null)}
            style={{ background: "none", border: "none", color: "var(--ip-error)", fontSize: 16, cursor: "pointer" }}
          >
            ✕
          </button>
        </div>
      )}

      {/* Navigation Tabs Bar */}
      <div
 style={{
 display: "flex",
 alignItems: "center",
 gap: 10,
 background: "var(--ip-paper)",
 padding: 8,
 borderRadius: 12,
 border: "1px solid var(--ip-line)",
 marginBottom: 24,
 overflowX: "auto",
 }}
 >
         {[
          { id: "maps", label: " Google Maps Geo-Prospector", badge: `${mapsResults.length} in area` },
          { id: "apollo", label: " Apollo People & Committees", badge: `${apolloResults.length} leads` },
        ].map((tab) => (
          <button
 key={tab.id}
 type="button"
 onClick={() => setActiveTab(tab.id as any)}
 style={{
 display: "inline-flex",
 alignItems: "center",
 gap: 8,
 padding: "10px 16px",
 borderRadius: 8,
 border: "none",
 fontSize: 13,
 fontWeight: 700,
 cursor: "pointer",
 background: activeTab === tab.id ? "var(--ip-primary)" : "transparent",
 color: activeTab === tab.id ? "var(--ip-on-primary)" : "var(--ip-muted)",
 transition: "all 0.15s ease",
 whiteSpace: "nowrap",
 }}
 >
            <span>{tab.label}</span>
            <span
 style={{
 fontSize: 11,
 padding: "2px 8px",
 borderRadius: 999,
 background: activeTab === tab.id ? "color-mix(in srgb, var(--ip-on-primary) 12%, transparent)" : "var(--ip-surface-2)",
 color: activeTab === tab.id ? "var(--ip-on-primary)" : "var(--ip-ink)",
 }}
 >
 {tab.badge}
            </span>
          </button>
 ))}
      </div>

 {/* =========================================================================
 TAB 1: GOOGLE MAPS HYPERLOCAL GEO-PROSPECTOR
 ========================================================================= */}
 {activeTab === "maps" && (
        <div>
 {/* Controls Card */}
          <div
 style={{
 background: "var(--ip-surface)",
 border: "1px solid var(--ip-line-strong)",
 borderRadius: 12,
 padding: 24,
 marginBottom: 24,
 boxShadow: "0 2px 8px rgba(15, 23, 42, 0.04)",
 }}
 >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16 }}>
              <div>
                <h3 style={{ fontSize: 17, fontWeight: 800, color: "var(--ip-ink)", margin: 0 }}>
 Hyperlocal Google Maps B2B Establishment Radar
                </h3>
                <p style={{ fontSize: 13, color: "var(--ip-muted)", margin: "4px 0 0 0" }}>
 Discover real businesses around any targeted area, industrial corridor, or postal radius using Google Places.
                </p>
              </div>
              <div style={{ display: "flex", gap: 10 }}>
                <button
 type="button"
 onClick={handleImportSelectedMapsLeads}
 disabled={importing || selectedPlaceIds.length === 0}
 style={{
 padding: "9px 18px",
 borderRadius: 8,
 background: "#059669",
 color: "#ffffff",
 border: "none",
 fontSize: 13,
 fontWeight: 700,
 cursor: importing || selectedPlaceIds.length === 0 ? "not-allowed" : "pointer",
 boxShadow: "0 2px 6px rgba(5, 150, 105, 0.25)",
 }}
 >
 {importing ? "Importing..." : `✓ Import (${selectedPlaceIds.length}) to CRM Leads`}
                </button>
              </div>
            </div>

 {/* Inputs Grid */}
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: 14, marginBottom: 16 }}>
              <div>
                <label style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-ink)", display: "block", marginBottom: 6 }}>
 Target Industry or Search Term:
                </label>
                <input
 type="text"
 value={mapsQuery}
 onChange={(e) => setMapsQuery(e.target.value)}
 placeholder="e.g. Logistics & Freight Transport, Precision Tooling, CNC Machining"
 style={{
 width: "100%",
 padding: "9px 12px",
 borderRadius: 8,
 border: "1px solid var(--ip-line-strong)",
 fontSize: 13.5,
 color: "var(--ip-ink)",
 outline: "none",
 }}
                />
              </div>

              <div>
                <label style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-ink)", display: "block", marginBottom: 6 }}>
 Target Locality, Industrial Area or City:
                </label>
                <input
 type="text"
 value={mapsLocation}
 onChange={(e) => setMapsLocation(e.target.value)}
 placeholder="e.g. Hubballi, Karnataka or Peenya Industrial Area, Bengaluru"
 style={{
 width: "100%",
 padding: "9px 12px",
 borderRadius: 8,
 border: "1px solid var(--ip-line-strong)",
 fontSize: 13.5,
 color: "var(--ip-ink)",
 outline: "none",
 }}
                />
              </div>

              <div>
                <label style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-ink)", display: "block", marginBottom: 6 }}>
 Search Radius: <strong style={{ color: "var(--ip-primary)" }}>{mapsRadius} km</strong>
                </label>
                <input
 type="range"
 aria-label="Search radius in kilometers"
 min="5"
 max="50"
 step="5"
 value={mapsRadius}
 onChange={(e) => setMapsRadius(Number(e.target.value))}
 style={{ width: "100%", marginTop: 6, accentColor: "var(--ip-primary)" }}
                />
              </div>

              <div style={{ display: "flex", alignItems: "flex-end" }}>
                <button
 type="button"
 onClick={() => handleMapsSearch()}
 disabled={mapsLoading}
 style={{
 width: "100%",
 padding: "10px 16px",
 borderRadius: 8,
 background: "var(--ip-primary)",
 color: "var(--ip-on-primary)",
 border: "none",
 fontSize: 13,
 fontWeight: 700,
 cursor: mapsLoading ? "not-allowed" : "pointer",
 }}
 >
 {mapsLoading ? "Scanning Google Maps..." : " Scan Area on Google Maps"}
                </button>
              </div>
            </div>

 {/* Quick Locality Presets */}
            <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap", paddingTop: 10, borderTop: "1px solid #f1f5f9" }}>
              <span style={{ fontSize: 11, fontWeight: 700, color: "var(--ip-muted)", textTransform: "uppercase" }}>
 Industrial Corridor Presets:
              </span>
 {[
 { label: " Hubballi Industrial Suburb", loc: "Hubballi, Karnataka", q: "Logistics & Fleet Transport" },
 { label: " Peenya Industrial Area, Bengaluru", loc: "Peenya Industrial Area, Bengaluru", q: "Precision CNC Tooling & Machining" },
 { label: " MIDC Chakan & Bhosari, Pune", loc: "MIDC Chakan, Pune", q: "Automotive Ancillary & Stamping" },
 { label: " Bhiwandi Logistics Corridor, Mumbai", loc: "Bhiwandi, Mumbai", q: "Cold Storage & Warehousing" },
 { label: " Whitefield Tech Zone, Bengaluru", loc: "Whitefield, Bengaluru", q: "Enterprise IT & RevOps SaaS" },
 ].map((p, i) => (
                <button
 key={i}
 type="button"
 onClick={() => {
 setMapsLocation(p.loc);
 setMapsQuery(p.q);
 handleMapsSearch(p.loc, p.q);
 }}
 style={{
 padding: "4px 10px",
 borderRadius: 999,
 background: "var(--ip-surface-2)",
 border: "1px solid var(--ip-line-strong)",
 fontSize: 11.5,
 fontWeight: 600,
 color: "var(--ip-ink)",
 cursor: "pointer",
 }}
 >
 {p.label}
                </button>
 ))}
            </div>
          </div>

 {/* Results List */}
                    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            {!mapsLoading && mapsResults.length === 0 && (
              <div style={{ background: "var(--ip-surface)", border: "1px dashed var(--ip-line-strong)", borderRadius: 12, padding: 32, textAlign: "center", color: "var(--ip-muted)", fontSize: 13.5 }}>
                No companies loaded yet. Enter a category and location, then search Google Places.
              </div>
            )}
            {mapsResults.map((place) => {
 const isSelected = selectedPlaceIds.includes(place.place_id);
 return (
                <div
 key={place.place_id}
 style={{
 background: "var(--ip-surface)",
 border: isSelected ? "1.5px solid #6366f1" : "1px solid #cbd5e1",
 borderRadius: 12,
 padding: 20,
 boxShadow: isSelected ? "0 4px 14px rgba(99, 102, 241, 0.12)" : "0 1px 3px rgba(15, 23, 42, 0.04)",
 transition: "all 0.15s ease",
 }}
 >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 14 }}>
                    <div style={{ display: "flex", alignItems: "flex-start", gap: 14 }}>
                      <input
 type="checkbox"
 checked={isSelected}
 onChange={() => togglePlaceSelect(place.place_id)}
 style={{ width: 18, height: 18, marginTop: 4, cursor: "pointer", accentColor: "var(--ip-primary)" }}
                      />
                      <div>
                        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                          <h4 style={{ fontSize: 16, fontWeight: 800, color: "var(--ip-ink)", margin: 0 }}>
 {place.name}
                          </h4>
                                                    {place.rating != null && (
                            <span style={{ fontSize: 11, fontWeight: 700, padding: "2px 8px", borderRadius: 4, background: "var(--ip-warning-soft)", color: "var(--ip-warning)" }}>
                              {place.rating} ({place.user_ratings_total ?? 0} reviews)
                            </span>
                          )}
                        </div>
                        <div style={{ fontSize: 13, color: "var(--ip-muted)", marginTop: 4 }}>
 {place.formatted_address}
                        </div>
                                                <div style={{ display: "flex", alignItems: "center", gap: 14, fontSize: 12.5, color: "var(--ip-muted)", marginTop: 6, flexWrap: "wrap" }}>
                          {place.phone_number && <span> <strong>{place.phone_number}</strong></span>}
                          {place.website && (
                            <a href={place.website} target="_blank" rel="noopener noreferrer" style={{ color: "var(--ip-primary)", fontWeight: 600 }}>
                              {place.domain || place.website}
                            </a>
                          )}
                        </div>
                      </div>
                    </div>

                    <div style={{ display: "flex", gap: 8 }}>
                      <button
 type="button"
 onClick={() => togglePlaceSelect(place.place_id)}
 style={{
 padding: "6px 14px",
 borderRadius: 6,
 background: isSelected ? "#eef2ff" : "#ffffff",
 color: isSelected ? "#4338ca" : "#334155",
 border: "1px solid var(--ip-line-strong)",
 fontSize: 12,
 fontWeight: 700,
 cursor: "pointer",
 }}
 >
 {isSelected ? "✓ Selected" : "+ Select"}
                      </button>
                    </div>
                  </div>

 {/* Auto-Enriched Key People Card (Apollo + OSINT Cascade) */}
 {place.enriched_people && place.enriched_people.length > 0 && (
                    <div style={{ marginTop: 16, paddingTop: 14, borderTop: "1px solid #f1f5f9" }}>
                      <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 10 }}>
                        <span style={{ fontSize: 13 }}><UiIcon name="bolt" size={16} /></span>
                        <span style={{ fontSize: 11.5, fontWeight: 700, color: "var(--ip-primary)", textTransform: "uppercase" }}>
 Discovered Decision Makers (Apollo + OSINT Registry Cascade)
                        </span>
                      </div>
                      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: 10 }}>
 {place.enriched_people.map((person, idx) => (
                          <div
 key={idx}
 style={{
 background: "var(--ip-paper)",
 border: "1px solid var(--ip-line)",
 borderRadius: 8,
 padding: "10px 14px",
 display: "flex",
 justifyContent: "space-between",
 alignItems: "center",
 }}
 >
                            <div>
                              <div style={{ fontSize: 13, fontWeight: 700, color: "var(--ip-ink)" }}>
 {person.name} <span style={{ fontSize: 10.5, fontWeight: 600, color: "var(--ip-muted)" }}>({person.seniority})</span>
                              </div>
                              <div style={{ fontSize: 11.5, color: "var(--ip-muted)" }}>{person.title}</div>
                              <div style={{ fontSize: 11, color: "#059669", marginTop: 2, fontWeight: 600 }}>
 {person.email} • {person.phone}
                              </div>
                            </div>
                            <a
 href={`https://wa.me/${person.phone?.replace(/[^0-9]/g, "")}?text=Hi%20${encodeURIComponent(person.name)},%20reaching%20out%20regarding%20${encodeURIComponent(place.name)}.`}
 target="_blank"
 rel="noopener noreferrer"
 style={{
 padding: "4px 8px",
 borderRadius: 6,
 background: "#059669",
 color: "#ffffff",
 fontSize: 11,
 fontWeight: 700,
 textDecoration: "none",
 }}
 >
 WhatsApp
                            </a>
                          </div>
 ))}
                      </div>
                    </div>
 )}
                </div>
 );
 })}
          </div>
        </div>
 )}

 {/* =========================================================================
 TAB 2: APOLLO MULTI-FILTER PEOPLE & BUYING COMMITTEES
 ========================================================================= */}
 {activeTab === "apollo" && (
        <div>
          <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line-strong)", borderRadius: 12, padding: 24, marginBottom: 24 }}>
            <h3 style={{ fontSize: 17, fontWeight: 800, color: "var(--ip-ink)", margin: "0 0 6px 0" }}>
               Apollo.io People &amp; Buying Committees
            </h3>
            <p style={{ fontSize: 13, color: "var(--ip-muted)", margin: "0 0 16px 0" }}>
              Search Apollo's people database by company or domain. Emails and phone numbers are shown only when Apollo returns them for your plan.
            </p>

            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: 14, marginBottom: 14 }}>
              <div>
                <label style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-ink)", display: "block", marginBottom: 6 }}>
 Target Company Name:
                </label>
                <input
 type="text"
 value={apolloCompany}
 onChange={(e) => setApolloCompany(e.target.value)}
 placeholder="e.g. VRL Logistics, Apex Precision, Bharat Forge"
 style={{ width: "100%", padding: "9px 12px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", fontSize: 13.5, color: "var(--ip-ink)" }}
                />
              </div>
              <div>
                <label style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-ink)", display: "block", marginBottom: 6 }}>
 Corporate Domain:
                </label>
                <input
 type="text"
 value={apolloDomain}
 onChange={(e) => setApolloDomain(e.target.value)}
 placeholder="e.g. vrllogistics.com"
 style={{ width: "100%", padding: "9px 12px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", fontSize: 13.5, color: "var(--ip-ink)" }}
                />
              </div>
              <div style={{ display: "flex", alignItems: "flex-end" }}>
                <button
 type="button"
 onClick={handleApolloSearch}
 disabled={apolloLoading}
 style={{ width: "100%", padding: "10px 16px", borderRadius: 8, background: "var(--ip-primary)", color: "var(--ip-on-primary)", border: "none", fontSize: 13, fontWeight: 700, cursor: "pointer" }}
 >
 {apolloLoading ? "Searching Apollo..." : " Query Apollo Buying Committees"}
                </button>
              </div>
            </div>
          </div>

 {/* Apollo Cards Grid */}
                    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(340px, 1fr))", gap: 16 }}>
            {!apolloLoading && apolloResults.length === 0 && (
              <div style={{ background: "var(--ip-surface)", border: "1px dashed var(--ip-line-strong)", borderRadius: 12, padding: 32, textAlign: "center", color: "var(--ip-muted)", fontSize: 13.5 }}>
                No people loaded yet. Enter a company or domain, then query Apollo.
              </div>
            )}
            {apolloResults.map((person) => (
              <div
 key={person.id}
 style={{
 background: "var(--ip-surface)",
 border: "1px solid var(--ip-line-strong)",
 borderRadius: 12,
 padding: 20,
 boxShadow: "0 2px 6px rgba(15, 23, 42, 0.04)",
 display: "flex",
 flexDirection: "column",
 justifyContent: "space-between",
 }}
 >
                <div>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 8 }}>
                    <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                      <div style={{ width: 36, height: 36, borderRadius: "50%", background: "var(--ip-primary)", color: "var(--ip-on-primary)", display: "flex", alignItems: "center", justifyContent: "center", fontWeight: 700, fontSize: 13 }}>
 {person.name.split(" ").map((n) => n[0]).join("")}
                      </div>
                      <div>
                        <h4 style={{ fontSize: 15, fontWeight: 800, color: "var(--ip-ink)", margin: 0 }}>
 {person.name}
                        </h4>
                        <div style={{ fontSize: 12, color: "var(--ip-muted)" }}>{person.title}</div>
                      </div>
                    </div>
                                        <span style={{ fontSize: 10.5, fontWeight: 700, padding: "2px 8px", borderRadius: 4, background: person.email_status === "verified" ? "#dcfce7" : "#f1f5f9", color: person.email_status === "verified" ? "#166534" : "#475569" }}>
                      {person.email_status === "verified" ? "VERIFIED" : "EMAIL LOCKED"}
                    </span>
                  </div>

                  <div style={{ fontSize: 13, color: "var(--ip-ink)", margin: "10px 0" }}>
                    <strong>{person.organization_name || "Company not provided"}</strong>
                    {person.city ? ` • ${person.city}` : ""}
                  </div>

                  <div style={{ background: "var(--ip-paper)", padding: "10px 12px", borderRadius: 8, fontSize: 12, display: "flex", flexDirection: "column", gap: 4 }}>
                    {person.email ? (
                      <div> <span style={{ color: "var(--ip-ink)", fontWeight: 600 }}>{person.email}</span></div>
                    ) : (
                      <div style={{ color: "var(--ip-muted)" }}>Email not returned by Apollo</div>
                    )}
                    {person.phone_numbers[0] && (
                      <div> <span style={{ color: "var(--ip-ink)", fontWeight: 600 }}>{person.phone_numbers[0]}</span></div>
                    )}
 {person.annual_revenue && (
                      <div> ARR: <strong style={{ color: "var(--ip-ink)" }}>{person.annual_revenue}</strong></div>
 )}
                  </div>
                </div>

                <div style={{ display: "flex", gap: 8, marginTop: 16 }}>
                  <button
 type="button"
 onClick={() => handleImportSingleApolloPerson(person)}
 style={{
 flex: 1,
 padding: "8px 14px",
 borderRadius: 6,
 background: "var(--ip-primary)",
 color: "var(--ip-on-primary)",
 border: "none",
 fontSize: 12.5,
 fontWeight: 700,
 cursor: "pointer",
 }}
 >
 + Import to CRM
                  </button>
 {person.linkedin_url && (
                    <a
 href={person.linkedin_url}
 target="_blank"
 rel="noopener noreferrer"
 style={{
 padding: "8px 12px",
 borderRadius: 6,
 background: "#0077b5",
 color: "#ffffff",
 fontSize: 12.5,
 fontWeight: 700,
 textDecoration: "none",
 }}
 >
 in
                    </a>
 )}
                </div>
              </div>
 ))}
          </div>
        </div>
 )}

      {/* Product-Aware ICP Targeting & Continuous Account Monitors */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))", gap: 16, marginTop: 24 }}>
        <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: 18 }}>
          <h3 style={{ fontSize: 15, fontWeight: 700, margin: "0 0 8px 0" }}>Product-Aware ICP Targeting</h3>
          <input
            type="text"
            value={icpProduct}
            onChange={(e) => setIcpProduct(e.target.value)}
            placeholder="Product name (e.g. Digital Vehicle Inspection)..."
            style={{ width: "100%", padding: "7px 10px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 13, marginBottom: 8 }}
          />
          <input
            type="text"
            value={icpDesc}
            onChange={(e) => setIcpDesc(e.target.value)}
            placeholder="Target use case / industry keywords..."
            style={{ width: "100%", padding: "7px 10px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 13, marginBottom: 8 }}
          />
          <button
            type="button"
            onClick={async () => {
              if (!icpProduct.trim() || !icpDesc.trim()) return;
              const res = await fetchWithAuth(`${API_BASE}/prospecting/product-targeting`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ product_name: icpProduct.trim(), product_description: icpDesc.trim() }),
              });
              if (res.ok) {
                const body = await res.json();
                setIcpMatches(body.matched_accounts || []);
              }
            }}
            style={{ padding: "7px 14px", borderRadius: 6, background: "var(--ip-primary)", color: "var(--ip-on-primary)", border: "none", fontSize: 13, fontWeight: 600, cursor: "pointer" }}
          >
            Find Matching Accounts
          </button>
          {icpMatches.length > 0 && (
            <ul style={{ margin: "10px 0 0", padding: "0 0 0 18px", fontSize: 12.5, color: "var(--ip-ink)" }}>
              {icpMatches.slice(0, 5).map((m) => (
                <li key={m.lead_id}><strong>{m.company_name}</strong> ({m.fit_score}% fit) — {m.fit_reasons.join(", ")}</li>
              ))}
            </ul>
          )}
        </div>

        <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: 18 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
            <h3 style={{ fontSize: 15, fontWeight: 700, margin: 0 }}>Continuous Account Monitors</h3>
            <button
              type="button"
              onClick={async () => {
                const res = await fetchWithAuth(`${API_BASE}/prospecting/monitors`);
                if (res.ok) setMonitors(await res.json());
              }}
              className="secondary"
              style={{ fontSize: 12, padding: "4px 8px", borderRadius: 6, color: "var(--ip-ink)" }}
            >
              Load
            </button>
          </div>
          <div style={{ display: "flex", gap: 8, marginBottom: 10 }}>
            <input
              type="text"
              value={monitorDomain}
              onChange={(e) => setMonitorDomain(e.target.value)}
              placeholder="Domain to watch (e.g. acme.com)..."
              style={{ flex: 1, padding: "7px 10px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 13 }}
            />
            <button
              type="button"
              onClick={async () => {
                if (!monitorDomain.trim()) return;
                const res = await fetchWithAuth(`${API_BASE}/prospecting/monitors`, {
                  method: "POST",
                  headers: { "Content-Type": "application/json" },
                  body: JSON.stringify({ domain: monitorDomain.trim() }),
                });
                if (res.ok) {
                  const created = await res.json();
                  setMonitors((prev) => [...prev, created]);
                  setMonitorDomain("");
                }
              }}
              style={{ padding: "7px 12px", borderRadius: 6, background: "#0f172a", color: "#fff", border: "none", fontSize: 13, fontWeight: 600, cursor: "pointer" }}
            >
              Watch
            </button>
          </div>
          <ul style={{ margin: 0, padding: "0 0 0 18px", fontSize: 13, color: "var(--ip-muted)" }}>
            {monitors.map((m) => <li key={m.id}>{m.domain} ({m.is_active ? "active" : "paused"})</li>)}
            {monitors.length === 0 && <li style={{ color: "var(--ip-faint)" }}>No domains on watchlist yet.</li>}
          </ul>
        </div>
      </div>

    </div>
 );
}
