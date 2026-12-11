"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { getApiBase } from "../../../lib/api-config";

type PublicInvoice = {
  invoice_number: string;
  customer_name: string;
  customer_email: string;
  amount: number;
  tax_amount: number;
  total_amount: number;
  currency: string;
  status: string;
  due_date: string | null;
  notes: string | null;
  issued_at: string;
  organization_name: string;
  is_signed: boolean;
  signature_name: string | null;
  signature_email: string | null;
  signed_at: string | null;
  signature_hash: string | null;
  payment_url: string | null;
};

const money = (value: number, currency: string) =>
  `${currency} ${Number(value || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

const card: React.CSSProperties = {
  background: "var(--ip-surface)",
  border: "1px solid var(--ip-line)",
  borderRadius: 16,
  padding: "32px 28px",
  boxShadow: "0 10px 25px -5px rgba(15, 23, 42, 0.06)",
};

const label: React.CSSProperties = { fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", textTransform: "uppercase", letterSpacing: "0.04em" };
const input: React.CSSProperties = {
  width: "100%", padding: "10px 14px", border: "1px solid var(--ip-line-strong)", borderRadius: 8,
  fontSize: 14, color: "var(--ip-ink)", background: "var(--ip-paper)", boxSizing: "border-box", outline: "none",
};

export default function PublicInvoicePage() {
  const params = useParams<{ token: string }>();
  const token = params?.token ?? "";
  const api = getApiBase();

  const [invoice, setInvoice] = useState<PublicInvoice | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "missing">("loading");
  const [signName, setSignName] = useState("");
  const [signEmail, setSignEmail] = useState("");
  const [consent, setConsent] = useState(false);
  const [signing, setSigning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    fetch(`${api}/commerce/public/invoices/${token}`, { cache: "no-store" })
      .then(async (res) => {
        if (!res.ok) throw new Error("missing");
        return res.json();
      })
      .then((data) => {
        if (cancelled) return;
        setInvoice(data);
        setSignEmail(data.customer_email || "");
        setState("ready");
      })
      .catch(() => !cancelled && setState("missing"));
    return () => { cancelled = true; };
  }, [token, api]);

  const sign = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!consent) { setError("Please confirm you agree to sign this invoice electronically."); return; }
    setSigning(true);
    try {
      const res = await fetch(`${api}/commerce/public/invoices/${token}/sign`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ signature_name: signName, signature_email: signEmail, consent }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || "Could not sign the invoice. Please try again.");
      setInvoice(data);
    } catch (err: any) {
      setError(err?.message || "Could not sign the invoice. Please try again.");
    } finally {
      setSigning(false);
    }
  };

  if (state === "loading") {
    return <div style={{ minHeight: "60vh", display: "flex", alignItems: "center", justifyContent: "center", color: "var(--ip-muted)" }}>Loading invoice…</div>;
  }
  if (state === "missing" || !invoice) {
    return (
      <div style={{ minHeight: "60vh", display: "flex", alignItems: "center", justifyContent: "center", padding: 24 }}>
        <div style={{ ...card, maxWidth: 480, textAlign: "center" }}>
          <h1 style={{ fontSize: 20, color: "var(--ip-ink)", margin: "0 0 8px" }}>Invoice not found</h1>
          <p style={{ color: "var(--ip-muted)", fontSize: 14, margin: 0 }}>This invoice link is invalid or has been revoked. Please contact the sender for a new link.</p>
        </div>
      </div>
    );
  }

  const pdfHref = `${api}/commerce/public/invoices/${token}/pdf`;

  return (
    <div style={{ minHeight: "85vh", padding: "40px 16px", background: "var(--ip-paper)" }}>
      <div style={{ maxWidth: 760, margin: "0 auto", display: "flex", flexDirection: "column", gap: 20 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 12 }}>
          <div>
            <div style={label}>{invoice.organization_name}</div>
            <h1 style={{ fontSize: 26, fontWeight: 700, color: "var(--ip-ink)", margin: "4px 0 0" }}>Invoice {invoice.invoice_number}</h1>
          </div>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
            <a href={pdfHref} download style={{ padding: "9px 16px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", background: "var(--ip-surface)", color: "var(--ip-ink)", fontSize: 13, fontWeight: 600, textDecoration: "none" }}>
              Download PDF
            </a>
            {invoice.payment_url && invoice.status !== "paid" && (
              <a href={invoice.payment_url} target="_blank" rel="noreferrer" style={{ padding: "9px 16px", borderRadius: 8, border: "none", background: "linear-gradient(135deg,#4f46e5,#6366f1)", color: "#fff", fontSize: 13, fontWeight: 600, textDecoration: "none" }}>
                Pay {money(invoice.total_amount, invoice.currency)}
              </a>
            )}
          </div>
        </div>

        <div style={card}>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: 16, marginBottom: 20 }}>
            <div><div style={label}>Bill To</div><div style={{ fontSize: 15, fontWeight: 600, color: "var(--ip-ink)" }}>{invoice.customer_name}</div><div style={{ fontSize: 13, color: "var(--ip-muted)" }}>{invoice.customer_email}</div></div>
            <div><div style={label}>Issued</div><div style={{ fontSize: 14, color: "var(--ip-ink)" }}>{new Date(invoice.issued_at).toLocaleDateString()}</div></div>
            <div><div style={label}>Due Date</div><div style={{ fontSize: 14, color: "var(--ip-ink)" }}>{invoice.due_date ? new Date(invoice.due_date).toLocaleDateString() : "-"}</div></div>
            <div><div style={label}>Status</div><div style={{ fontSize: 14, fontWeight: 600, color: invoice.status === "paid" ? "var(--ip-success)" : "var(--ip-ink)" }}>{invoice.status.toUpperCase()}</div></div>
          </div>

          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 14 }}>
            <tbody>
              <tr><td style={{ padding: "8px 0", color: "var(--ip-muted)" }}>Subtotal</td><td style={{ textAlign: "right" }}>{money(invoice.amount, invoice.currency)}</td></tr>
              <tr><td style={{ padding: "8px 0", color: "var(--ip-muted)" }}>Tax</td><td style={{ textAlign: "right" }}>{money(invoice.tax_amount, invoice.currency)}</td></tr>
              <tr><td style={{ padding: "10px 0 0", fontWeight: 700, color: "var(--ip-ink)", borderTop: "1px solid var(--ip-line)" }}>Total</td><td style={{ textAlign: "right", fontWeight: 700, color: "var(--ip-ink)", borderTop: "1px solid var(--ip-line)" }}>{money(invoice.total_amount, invoice.currency)}</td></tr>
            </tbody>
          </table>

          {invoice.notes && <p style={{ fontSize: 13, color: "var(--ip-muted)", marginTop: 16, whiteSpace: "pre-wrap" }}>{invoice.notes}</p>}
        </div>

        {invoice.is_signed ? (
          <div style={{ ...card, borderColor: "var(--ip-success-soft)", background: "var(--ip-success-soft)" }}>
            <div style={label}>Customer Acceptance</div>
            <div style={{ fontSize: 15, fontWeight: 600, color: "var(--ip-success)", marginTop: 6 }}>Signed by {invoice.signature_name}</div>
            <div style={{ fontSize: 13, color: "var(--ip-ink)", marginTop: 4 }}>
              {invoice.signature_email} · {invoice.signed_at ? new Date(invoice.signed_at).toLocaleString() : ""}
            </div>
            {invoice.signature_hash && (
              <div style={{ fontSize: 11, color: "var(--ip-muted)", marginTop: 8, wordBreak: "break-all" }}>
                Document hash (SHA-256): {invoice.signature_hash}
              </div>
            )}
          </div>
        ) : invoice.status !== "cancelled" ? (
          <div style={card}>
            <div style={label}>Sign this invoice</div>
            <p style={{ fontSize: 13, color: "var(--ip-muted)", margin: "8px 0 16px" }}>
              Type your full legal name below to electronically accept this invoice. Your name, email, timestamp, IP address, and a document hash are recorded for audit.
            </p>
            {error && <div style={{ background: "var(--ip-error-soft)", border: "1px solid var(--ip-error-soft)", color: "var(--ip-error)", padding: "10px 14px", borderRadius: 8, fontSize: 13, marginBottom: 14 }}>{error}</div>}
            <form onSubmit={sign} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
              <div>
                <label style={{ display: "block", fontSize: 13, fontWeight: 600, color: "var(--ip-ink)", marginBottom: 6 }}>Full name</label>
                <input style={input} required minLength={2} value={signName} onChange={(e) => setSignName(e.target.value)} placeholder="e.g. Jane Doe" />
              </div>
              <div>
                <label style={{ display: "block", fontSize: 13, fontWeight: 600, color: "var(--ip-ink)", marginBottom: 6 }}>Email</label>
                <input style={input} required type="email" value={signEmail} onChange={(e) => setSignEmail(e.target.value)} placeholder="you@company.com" />
              </div>
              <label style={{ display: "flex", gap: 10, alignItems: "flex-start", fontSize: 13, color: "var(--ip-ink)", cursor: "pointer" }}>
                <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} style={{ marginTop: 2 }} />
                <span>I agree to sign this invoice electronically and confirm the details above are correct.</span>
              </label>
              <button type="submit" disabled={signing} style={{ padding: "11px 16px", borderRadius: 8, border: "none", background: signing ? "#94a3b8" : "linear-gradient(135deg,#4f46e5,#6366f1)", color: "#fff", fontSize: 14, fontWeight: 600, cursor: signing ? "wait" : "pointer" }}>
                {signing ? "Signing…" : "Sign invoice"}
              </button>
            </form>
          </div>
        ) : null}

        <p style={{ fontSize: 12, color: "var(--ip-faint)", textAlign: "center" }}>
          Shared securely via {invoice.organization_name}. This link is unique to this invoice.
        </p>
      </div>
    </div>
  );
}
