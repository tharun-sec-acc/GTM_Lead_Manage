"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";

type Step = {
  kicker: string;
  title: string;
  body: string;
  visual: "ad" | "inbox" | "pipeline" | "invoice" | "agent" | "roi";
};

const STEPS: Step[] = [
  {
    kicker: "01 · Capture",
    title: "A stranger clicks your ad",
    body: "The enquiry lands in InsightPilots automatically — contact details, source ad, and campaign attached. No spreadsheet, no lost lead.",
    visual: "ad",
  },
  {
    kicker: "02 · Converse",
    title: "Every channel, one inbox",
    body: "WhatsApp, Instagram, email and web chat arrive in a single shared inbox. Your AI sorts what's interested, what needs a human, and what bounced.",
    visual: "inbox",
  },
  {
    kicker: "03 · Convert",
    title: "Follow-ups that never slip",
    body: "Sequences send themselves, reminders surface at the right moment, and every deal shows its stage, owner and next step on one board.",
    visual: "pipeline",
  },
  {
    kicker: "04 · Bill",
    title: "Quote to paid invoice",
    body: "Send a quote, generate a tax invoice, share a payment link — and the customer signs and pays from a single public link. No chasing.",
    visual: "invoice",
  },
  {
    kicker: "05 · Compound",
    title: "AI agents do the busywork",
    body: "Research companies, draft outreach in 7 languages, score leads, and run workflows while your team sleeps. Every action is logged and reversible.",
    visual: "agent",
  },
  {
    kicker: "06 · Prove",
    title: "See the revenue, not just activity",
    body: "Ad spend joined to closed deals. You finally answer: which channel actually pays? Export everything anytime — your data is yours.",
    visual: "roi",
  },
];

function Visual({ kind }: { kind: Step["visual"] }) {
  const base: React.CSSProperties = {
    border: "1px solid #2c2c2e",
    borderRadius: 16,
    background: "#0a0a0b",
    padding: "18px",
    fontFamily: "ui-monospace, SFMono-Regular, Menlo, monospace",
    fontSize: 12,
    color: "#8e8e93",
    minHeight: 190,
  };
  const row = (label: string, value: string, accent = false) => (
    <div style={{ display: "flex", justifyContent: "space-between", padding: "7px 0", borderTop: "1px solid #1c1c1e" }}>
      <span>{label}</span>
      <strong style={{ color: accent ? "#fff" : "#f5f5f7", fontWeight: 600 }}>{value}</strong>
    </div>
  );
  switch (kind) {
    case "ad":
      return <div style={base}>{row("Google Ads · Campaign", "Monsoon Sale")} {row("Form fill", "Priya Sharma")} {row("Source", "google / cpc")} {row("Lead score", "82", true)}</div>;
    case "inbox":
      return <div style={base}>{row("WhatsApp", "Interested — send pricing")} {row("Email", "Meeting request")} {row("Instagram DM", "Price?")} {row("AI triage", "2 hot · 1 warm", true)}</div>;
    case "pipeline":
      return <div style={base}>{row("New", "18")} {row("Contacted", "9")} {row("Proposal", "4")} {row("Won", "₹4.2L", true)}</div>;
    case "invoice":
      return <div style={base}>{row("Invoice", "INV-2041")} {row("Amount", "₹1,45,000")} {row("Status", "Signed · Paid", true)} {row("Channel", "public link")}</div>;
    case "agent":
      return <div style={base}>{row("Task", "Research 50 SMEs")} {row("Agent", "Company intel")} {row("Outreach", "7 languages")} {row("Status", "running", true)}</div>;
    case "roi":
      return <div style={base}>{row("Ad spend", "₹82,000")} {row("Closed revenue", "₹4,20,000", true)} {row("ROAS", "5.1×")} {row("Export", "Excel · JSON")}</div>;
  }
}

export default function DemoPage() {
  const [index, setIndex] = useState(0);
  const [auto, setAuto] = useState(true);
  const step = STEPS[index];

  const next = useCallback(() => setIndex(i => Math.min(i + 1, STEPS.length - 1)), []);
  const prev = useCallback(() => setIndex(i => Math.max(i - 1, 0)), []);

  useEffect(() => {
    if (!auto) return;
    const t = setInterval(next, 6000);
    return () => clearInterval(t);
  }, [auto, next]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "ArrowRight") { setAuto(false); next(); }
      if (e.key === "ArrowLeft") { setAuto(false); prev(); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [next, prev]);

  return (
    <main style={{ minHeight: "100vh", background: "#000", color: "#f5f5f7", fontFamily: "system-ui, sans-serif" }}>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "20px 40px", borderBottom: "1px solid #1c1c1e" }}>
        <Link href="/" style={{ color: "#fff", fontWeight: 800, letterSpacing: "-.02em", textDecoration: "none", fontSize: 18 }}>InsightPilots</Link>
        <div style={{ display: "flex", gap: 16, alignItems: "center" }}>
          <span style={{ color: "#8e8e93", fontSize: 13 }}>{index + 1} / {STEPS.length}</span>
          <Link href="/register" style={{ background: "#fff", color: "#000", padding: "9px 18px", borderRadius: 999, fontWeight: 700, fontSize: 13, textDecoration: "none" }}>Start free</Link>
        </div>
      </header>

      <section style={{ maxWidth: 1100, margin: "0 auto", padding: "clamp(40px,7vw,90px) 24px", display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(320px,1fr))", gap: 48, alignItems: "center" }}>
        <div>
          <p style={{ color: "#8e8e93", fontSize: 12, fontWeight: 700, letterSpacing: ".2em", textTransform: "uppercase", margin: "0 0 16px" }}>{step.kicker}</p>
          <h1 style={{ fontSize: "clamp(34px,5vw,58px)", lineHeight: 1.02, letterSpacing: "-.04em", fontWeight: 800, margin: "0 0 18px" }}>{step.title}</h1>
          <p style={{ color: "#8e8e93", fontSize: 17, lineHeight: 1.6, maxWidth: 460, margin: "0 0 28px" }}>{step.body}</p>
          <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
            <button onClick={prev} disabled={index === 0} style={{ background: "transparent", border: "1px solid #2c2c2e", color: index === 0 ? "#3a3a3c" : "#f5f5f7", borderRadius: 999, padding: "10px 20px", fontWeight: 600, fontSize: 13, cursor: index === 0 ? "default" : "pointer" }}>Back</button>
            <button onClick={() => { setAuto(false); next(); }} disabled={index === STEPS.length - 1} style={{ background: index === STEPS.length - 1 ? "#1c1c1e" : "#fff", color: index === STEPS.length - 1 ? "#3a3a3c" : "#000", border: "none", borderRadius: 999, padding: "10px 22px", fontWeight: 700, fontSize: 13, cursor: index === STEPS.length - 1 ? "default" : "pointer" }}>{index === STEPS.length - 1 ? "Finish" : "Next"}</button>
            <button onClick={() => setAuto(a => !a)} style={{ background: "transparent", border: "none", color: "#8e8e93", fontSize: 12, cursor: "pointer", textDecoration: "underline" }}>{auto ? "Pause" : "Auto-play"}</button>
          </div>
          <div style={{ display: "flex", gap: 6, marginTop: 26 }}>
            {STEPS.map((_, i) => (
              <button key={i} onClick={() => { setAuto(false); setIndex(i); }} aria-label={`Step ${i + 1}`} style={{ width: i === index ? 26 : 8, height: 8, borderRadius: 999, border: "none", background: i === index ? "#fff" : "#2c2c2e", cursor: "pointer", transition: "width .25s, background .25s" }} />
            ))}
          </div>
        </div>
        <Visual key={index} kind={step.visual} />
      </section>

      <footer style={{ borderTop: "1px solid #1c1c1e", padding: "28px 40px", display: "flex", justifyContent: "space-between", color: "#8e8e93", fontSize: 13 }}>
        <span>One workflow, start to finish — ad click to paid invoice.</span>
        <Link href="/register" style={{ color: "#fff", fontWeight: 700, textDecoration: "none" }}>Get started →</Link>
      </footer>
    </main>
  );
}
