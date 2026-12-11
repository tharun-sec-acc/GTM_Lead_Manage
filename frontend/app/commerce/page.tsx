"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useAuth } from "../../lib/auth-context";
import { getApiBase } from "../../lib/api-config";
import UiIcon from "../../components/ui-icon";

const API_BASE = getApiBase();

interface Product {
 id: string;
 name: string;
 sku: string;
 category: string;
 unit_price: number;
 currency: string;
 recurring_interval: string | null;
 is_active: boolean;
}

interface QuoteItem {
 id: string;
 description: string;
 quantity: number;
 unit_price: number;
 discount_pct: number;
 total_price: number;
}

interface Quote {
 id: string;
 quote_number: string;
 title: string;
 customer_name: string;
 customer_email: string;
 subtotal: number;
 discount_amount: number;
 tax_amount: number;
 total_amount: number;
 currency: string;
 status: string;
 created_at: string;
 items: QuoteItem[];
}

interface Invoice {
 id: string;
 invoice_number: string;
 customer_name: string;
 customer_email: string;
 amount: number;
 tax_amount: number;
 total_amount: number;
 currency: string;
 status: string;
 due_date: string | null;
 signed_at?: string | null;
 created_at: string;
}

interface RazorpayOrder {
 order_id: string;
 amount: number;
 currency: string;
 receipt?: string;
 status: string;
 key_id: string;
 is_simulated: boolean;
 notes?: Record<string, any>;
}

export default function CommercePage() {
 const { token, organization } = useAuth();
 const [activeTab, setActiveTab] = useState<"quotes" | "products" | "invoices" | "razorpay">("quotes");
 const [products, setProducts] = useState<Product[]>([]);
 const [quotes, setQuotes] = useState<Quote[]>([]);
 const [invoices, setInvoices] = useState<Invoice[]>([]);
 const [loading, setLoading] = useState<boolean>(true);
 const [modalOpen, setModalOpen] = useState<"quote" | "product" | null>(null);

  // New Quote Form State
 const [quoteTitle, setQuoteTitle] = useState("");
 const [customerName, setCustomerName] = useState("");
 const [customerEmail, setCustomerEmail] = useState("");
 const [selectedProductId, setSelectedProductId] = useState("");
 const [quantity, setQuantity] = useState(1);
 const [discountPct, setDiscountPct] = useState(0);

  // New Product Form State
 const [prodName, setProdName] = useState("");
 const [prodSku, setProdSku] = useState("");
 const [prodPrice, setProdPrice] = useState(1000);
 const [prodCategory, setProdCategory] = useState("Service");
 const [prodRecurring, setProdRecurring] = useState("month");

  // Razorpay Modal & Action State
 const [rzpModalOpen, setRzpModalOpen] = useState(false);
 const [selectedInvoice, setSelectedInvoice] = useState<Invoice | null>(null);
 const [rzpOrder, setRzpOrder] = useState<RazorpayOrder | null>(null);
 const [rzpActiveTab, setRzpActiveTab] = useState<"checkout" | "link" | "subscription">("checkout");
 const [rzpLoading, setRzpLoading] = useState(false);
 const [rzpSuccessMsg, setRzpSuccessMsg] = useState<string | null>(null);
 const [rzpErrorMsg, setRzpErrorMsg] = useState<string | null>(null);
 const [generatedLinkData, setGeneratedLinkData] = useState<{ link_id: string; short_url: string; amount: number } | null>(null);
 const [generatedSubData, setGeneratedSubData] = useState<{ subscription_id: string; plan_id: string; short_url?: string } | null>(null);

  // Hub standalone forms
 const [hubAmount, setHubAmount] = useState(15000);
 const [hubCustomerName, setHubCustomerName] = useState("Bharat Retailers");
 const [hubCustomerEmail, setHubCustomerEmail] = useState("accounts@bharat.in");
 const [hubCustomerPhone, setHubCustomerPhone] = useState("+919876543210");
 const [hubDescription, setHubDescription] = useState("Monthly Growth Retainer");
 const [hubLinkResult, setHubLinkResult] = useState<any>(null);

 const [hubSubPlan, setHubSubPlan] = useState("InsightPilots Enterprise Retainer");
 const [arAging, setArAging] = useState<{ unpaid_count?: number; total_outstanding?: number; buckets?: Record<string, number> } | null>(null);
 const [fxRates, setFxRates] = useState<Record<string, number> | null>(null);
 const [hubSubAmount, setHubSubAmount] = useState(25000);
 const [hubSubPeriod, setHubSubPeriod] = useState("monthly");
 const [hubSubResult, setHubSubResult] = useState<any>(null);
 const [shareMsg, setShareMsg] = useState<string | null>(null);

 const headers: Record<string, string> = {
    "Content-Type": "application/json",
 ...(token ? { Authorization: `Bearer ${token}` } : {}),
 };

 const loadData = async () => {
 setLoading(true);
 try {
 const [prodRes, quoteRes, invRes] = await Promise.all([
 fetch(`${API_BASE}/commerce/products`, { headers, credentials: "include" }),
 fetch(`${API_BASE}/commerce/quotes`, { headers, credentials: "include" }),
 fetch(`${API_BASE}/commerce/invoices`, { headers, credentials: "include" }),
 ]);
 if (prodRes.ok) setProducts(await prodRes.json());
 if (quoteRes.ok) setQuotes(await quoteRes.json());
 if (invRes.ok) setInvoices(await invRes.json());
 } catch {
      // quiet fail in offline/mock
 } finally {
 setLoading(false);
 }
 };

 useEffect(() => {
 loadData();
 }, []);

 const handleCreateProduct = async (e: React.FormEvent) => {
 e.preventDefault();
 try {
 const res = await fetch(`${API_BASE}/commerce/products`, {
 method: "POST",
 headers,
 credentials: "include",
 body: JSON.stringify({
 name: prodName,
 sku: prodSku,
 category: prodCategory,
 unit_price: Number(prodPrice),
 currency: "INR",
 recurring_interval: prodRecurring === "none" ? null : prodRecurring,
 }),
 });
 if (res.ok) {
 setModalOpen(null);
 setProdName("");
 setProdSku("");
 loadData();
 }
 } catch {
 alert("Failed to create product");
 }
 };

 const handleCreateQuote = async (e: React.FormEvent) => {
 e.preventDefault();
 const selProd = products.find((p) => p.id === selectedProductId);
 const itemDesc = selProd ? selProd.name : "Custom Consulting Package";
 const unitPrice = selProd ? selProd.unit_price : 2500;

 try {
 const res = await fetch(`${API_BASE}/commerce/quotes`, {
 method: "POST",
 headers,
 credentials: "include",
 body: JSON.stringify({
 title: quoteTitle,
 customer_name: customerName,
 customer_email: customerEmail,
 currency: "INR",
 tax_amount: 150.0,
 items: [
 {
 product_id: selProd ? selProd.id : undefined,
 description: itemDesc,
 quantity: Number(quantity),
 unit_price: unitPrice,
 discount_pct: Number(discountPct),
 },
 ],
 }),
 });
 if (res.ok) {
 setModalOpen(null);
 setQuoteTitle("");
 setCustomerName("");
 setCustomerEmail("");
 loadData();
 }
 } catch {
 alert("Failed to create quote");
 }
 };

 const handleShareInvoice = async (inv: Invoice) => {
 setShareMsg(null);
 try {
 const res = await fetch(`${API_BASE}/commerce/invoices/${inv.id}/share`, { method: "POST", headers, credentials: "include" });
 const data = await res.json().catch(() => ({}));
 if (!res.ok) throw new Error(data.detail || "Could not create share link.");
 const url = `${window.location.origin}${data.share_path}`;
 try { await navigator.clipboard.writeText(url); } catch { /* clipboard unavailable */ }
 setShareMsg(`Share link copied for ${inv.invoice_number}: ${url}`);
 setTimeout(() => setShareMsg(null), 8000);
 } catch (err: any) {
 setShareMsg(err?.message || "Could not create share link.");
 }
 };

 const handlePayInvoiceGeneric = async (invoiceId: string) => {
 try {
 const res = await fetch(`${API_BASE}/commerce/invoices/${invoiceId}/pay?payment_method=manual_settlement`, {
 method: "POST",
 headers,
 credentials: "include",
 });
 if (res.ok) loadData();
 } catch {
 alert("Payment processing error");
 }
 };

  // Open Razorpay Checkout for an Invoice
 const handleOpenRazorpay = async (inv: Invoice) => {
 setSelectedInvoice(inv);
 setRzpLoading(true);
 setRzpSuccessMsg(null);
 setRzpErrorMsg(null);
 setGeneratedLinkData(null);
 setGeneratedSubData(null);
 setRzpModalOpen(true);
 setRzpActiveTab("checkout");

 try {
 const res = await fetch(`${API_BASE}/commerce/razorpay/order`, {
 method: "POST",
 headers,
 credentials: "include",
 body: JSON.stringify({
 amount: inv.total_amount,
 currency: inv.currency || "INR",
 invoice_id: inv.id,
 }),
 });
 if (res.ok) {
 const orderData = await res.json();
 setRzpOrder(orderData);
 } else {
 const err = await res.json();
 setRzpErrorMsg(err.detail || "Failed to create Razorpay order.");
 }
 } catch (e: any) {
 setRzpErrorMsg("Network error creating Razorpay order.");
 } finally {
 setRzpLoading(false);
 }
 };

  // Execute Simulated / Sandbox Settlement
 const handleSimulatedPayment = async () => {
 if (!selectedInvoice || !rzpOrder) return;
 setRzpLoading(true);
 setRzpErrorMsg(null);
 try {
 const simPaymentId = `pay_sim_${Date.now().toString().slice(-8)}`;
 const res = await fetch(`${API_BASE}/commerce/razorpay/verify-payment`, {
 method: "POST",
 headers,
 credentials: "include",
 body: JSON.stringify({
 razorpay_order_id: rzpOrder.order_id,
 razorpay_payment_id: simPaymentId,
 razorpay_signature: "sim_paid_sig",
 invoice_id: selectedInvoice.id,
 }),
 });

 if (res.ok) {
 setRzpSuccessMsg(`Payment of ₹${selectedInvoice.total_amount.toLocaleString()} settled successfully (ID: ${simPaymentId})! Invoice marked PAID.`);
 loadData();
 } else {
 const err = await res.json();
 setRzpErrorMsg(err.detail || "Payment verification failed.");
 }
 } catch (e: any) {
 setRzpErrorMsg("Failed to verify simulated payment.");
 } finally {
 setRzpLoading(false);
 }
 };

  // Launch Live Razorpay Checkout Modal
 const handleLiveCheckout = async () => {
 if (!rzpOrder || !selectedInvoice) return;
 if (typeof window === "undefined") return;

 const loadScript = (): Promise<boolean> => {
 return new Promise((resolve) => {
 if ((window as any).Razorpay) return resolve(true);
 const script = document.createElement("script");
 script.src = "https://checkout.razorpay.com/v1/checkout.js";
 script.onload = () => resolve(true);
 script.onerror = () => resolve(false);
 document.body.appendChild(script);
 });
 };

 const loaded = await loadScript();
 if (!loaded) {
 setRzpErrorMsg("Could not load Razorpay SDK. Please check network.");
 return;
 }

 const options = {
 key: rzpOrder.key_id,
 amount: rzpOrder.amount,
 currency: rzpOrder.currency,
 name: organization?.name || "InsightPilots Enterprise",
 description: `Invoice ${selectedInvoice.invoice_number}`,
 order_id: rzpOrder.order_id,
 handler: async function (response: any) {
 setRzpLoading(true);
 const res = await fetch(`${API_BASE}/commerce/razorpay/verify-payment`, {
 method: "POST",
 headers,
 credentials: "include",
 body: JSON.stringify({
 razorpay_order_id: response.razorpay_order_id,
 razorpay_payment_id: response.razorpay_payment_id,
 razorpay_signature: response.razorpay_signature,
 invoice_id: selectedInvoice.id,
 }),
 });
 setRzpLoading(false);
 if (res.ok) {
 setRzpSuccessMsg(`Live payment captured! ID: ${response.razorpay_payment_id}.`);
 loadData();
 } else {
 setRzpErrorMsg("Signature verification failed.");
 }
 },
 prefill: {
 name: selectedInvoice.customer_name,
 email: selectedInvoice.customer_email,
 },
 theme: { color: "#0c2340" },
 };

 const rzp = new (window as any).Razorpay(options);
 rzp.open();
 };

  // Generate Hosted Payment Link for Selected Invoice
 const handleGenerateInvoiceLink = async () => {
 if (!selectedInvoice) return;
 setRzpLoading(true);
 setRzpErrorMsg(null);
 try {
 const res = await fetch(`${API_BASE}/commerce/razorpay/payment-link`, {
 method: "POST",
 headers,
 credentials: "include",
 body: JSON.stringify({
 amount: selectedInvoice.total_amount,
 customer_name: selectedInvoice.customer_name,
 customer_email: selectedInvoice.customer_email,
 description: `Payment for Invoice ${selectedInvoice.invoice_number}`,
 invoice_id: selectedInvoice.id,
 }),
 });
 if (res.ok) {
 const linkData = await res.json();
 setGeneratedLinkData(linkData);
 } else {
 const err = await res.json();
 setRzpErrorMsg(err.detail || "Failed to generate payment link.");
 }
 } catch {
 setRzpErrorMsg("Error generating payment link.");
 } finally {
 setRzpLoading(false);
 }
 };

  // Create Recurring Subscription for Selected Invoice
 const handleCreateInvoiceSubscription = async () => {
 if (!selectedInvoice) return;
 setRzpLoading(true);
 setRzpErrorMsg(null);
 try {
 const res = await fetch(`${API_BASE}/commerce/razorpay/subscription`, {
 method: "POST",
 headers,
 credentials: "include",
 body: JSON.stringify({
 plan_name: `Retainer: ${selectedInvoice.customer_name}`,
 amount: selectedInvoice.total_amount,
 period: "monthly",
 interval: 1,
 total_count: 12,
 customer_name: selectedInvoice.customer_name,
 customer_email: selectedInvoice.customer_email,
 }),
 });
 if (res.ok) {
 const subData = await res.json();
 setGeneratedSubData(subData);
 } else {
 const err = await res.json();
 setRzpErrorMsg(err.detail || "Failed to create subscription mandate.");
 }
 } catch {
 setRzpErrorMsg("Error creating subscription.");
 } finally {
 setRzpLoading(false);
 }
 };

  // Hub: Standalone Dynamic Payment Link Creation
 const handleHubGenerateLink = async (e: React.FormEvent) => {
 e.preventDefault();
 setRzpLoading(true);
 setHubLinkResult(null);
 try {
 const res = await fetch(`${API_BASE}/commerce/razorpay/payment-link`, {
 method: "POST",
 headers,
 credentials: "include",
 body: JSON.stringify({
 amount: Number(hubAmount),
 customer_name: hubCustomerName,
 customer_email: hubCustomerEmail,
 customer_phone: hubCustomerPhone,
 description: hubDescription,
 }),
 });
 if (res.ok) {
 setHubLinkResult(await res.json());
 } else {
 alert("Failed to generate payment link.");
 }
 } catch {
 alert("Error generating payment link.");
 } finally {
 setRzpLoading(false);
 }
 };

  // Hub: Standalone Subscription Mandate Creation
 const handleHubCreateSubscription = async (e: React.FormEvent) => {
 e.preventDefault();
 setRzpLoading(true);
 setHubSubResult(null);
 try {
 const res = await fetch(`${API_BASE}/commerce/razorpay/subscription`, {
 method: "POST",
 headers,
 credentials: "include",
 body: JSON.stringify({
 plan_name: hubSubPlan,
 amount: Number(hubSubAmount),
 period: hubSubPeriod,
 interval: 1,
 total_count: 12,
 }),
 });
 if (res.ok) {
 setHubSubResult(await res.json());
 } else {
 alert("Failed to setup subscription plan.");
 }
 } catch {
 alert("Error setting up subscription.");
 } finally {
 setRzpLoading(false);
 }
 };

 return (
    <div style={{ padding: "28px 32px", maxWidth: 1240, margin: "0 auto" }}>
 {/* Header */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 28 }}>
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <h1 style={{ fontSize: 24, fontWeight: 800, margin: 0, color: "var(--ip-ink)" }}>
 Commerce, CPQ &amp; Payment Gateway
            </h1>
            <span style={{ fontSize: 11, fontWeight: 750, background: "#0c2340", color: "#3395ff", padding: "3px 8px", borderRadius: 6, letterSpacing: "0.04em" }}>
 RAZORPAY INTEGRATED
            </span>
          </div>
          <p style={{ margin: "6px 0 0 0", fontSize: 14, color: "var(--ip-muted)" }}>
 Product catalogue, CPQ quotes, Indian &amp; global UPI/card invoicing, and automated ledger settlement for {organization?.name || "InsightPilots"}.
          </p>
        </div>
        <div style={{ display: "flex", gap: 10 }}>
          <button
 onClick={() => setModalOpen("product")}
 style={{
 background: "var(--ip-surface)",
 border: "1px solid var(--ip-line-strong)",
 padding: "9px 16px",
 borderRadius: 8,
 fontSize: 13,
 fontWeight: 600,
 cursor: "pointer",
 }}
 >
 + Add Product
          </button>
          <button
 onClick={() => setModalOpen("quote")}
 style={{
 background: "var(--ip-primary)",
 color: "var(--ip-on-primary)",
 border: "none",
 padding: "9px 18px",
 borderRadius: 8,
 fontSize: 13,
 fontWeight: 600,
 cursor: "pointer",
 }}
 >
 + New Quote
          </button>
        </div>
      </div>

 {/* Navigation Tabs */}
      <div style={{ display: "flex", gap: 8, borderBottom: "1px solid var(--ip-line)", marginBottom: 24 }}>
 {[
 { key: "quotes", label: `CPQ Quotes (${quotes.length})` },
 { key: "products", label: `Product Catalogue (${products.length})` },
 { key: "invoices", label: `Invoices & Payments (${invoices.length})` },
 { key: "razorpay", label: " Razorpay Gateway Hub" },
 ].map((tab) => (
          <button
 key={tab.key}
 onClick={() => setActiveTab(tab.key as any)}
 style={{
 background: "none",
 border: "none",
 borderBottom: activeTab === tab.key ? "2px solid #0c2340" : "2px solid transparent",
 padding: "10px 16px",
 fontSize: 13,
 fontWeight: activeTab === tab.key ? 700 : 500,
 color: activeTab === tab.key ? "#0c2340" : "#64748b",
 cursor: "pointer",
 }}
 >
 {tab.label}
          </button>
 ))}
      </div>

 {/* Tab: Quotes */}
 {activeTab === "quotes" && (
        <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, overflow: "hidden" }}>
          <table style={{ width: "100%", borderCollapse: "collapse", textAlign: "left", fontSize: 13 }}>
            <thead>
              <tr style={{ background: "var(--ip-paper)", borderBottom: "1px solid var(--ip-line)", color: "var(--ip-muted)" }}>
                <th style={{ padding: "12px 16px" }}>Quote #</th>
                <th style={{ padding: "12px 16px" }}>Customer / Deal</th>
                <th style={{ padding: "12px 16px" }}>Subtotal</th>
                <th style={{ padding: "12px 16px" }}>Discount</th>
                <th style={{ padding: "12px 16px" }}>Total Amount</th>
                <th style={{ padding: "12px 16px" }}>Status</th>
                <th style={{ padding: "12px 16px" }}>Date</th>
              </tr>
            </thead>
            <tbody>
 {quotes.length === 0 ? (
                <tr>
                  <td colSpan={7} style={{ padding: "40px", textAlign: "center", color: "var(--ip-faint)" }}>
 No quotes generated yet. Click "+ New Quote" to create an automated CPQ proposal.
                  </td>
                </tr>
 ) : (
 quotes.map((q) => (
                  <tr key={q.id} style={{ borderBottom: "1px solid #f1f5f9" }}>
                    <td style={{ padding: "12px 16px", fontWeight: 600, color: "var(--ip-primary)" }}>{q.quote_number}</td>
                    <td style={{ padding: "12px 16px" }}>
                      <div style={{ fontWeight: 600, color: "var(--ip-ink)" }}>{q.title}</div>
                      <div style={{ fontSize: 12, color: "var(--ip-muted)" }}>{q.customer_name} ({q.customer_email})</div>
                    </td>
                    <td style={{ padding: "12px 16px" }}>₹{q.subtotal.toLocaleString()}</td>
                    <td style={{ padding: "12px 16px", color: "#16a34a" }}>-₹{q.discount_amount.toLocaleString()}</td>
                    <td style={{ padding: "12px 16px", fontWeight: 700, color: "var(--ip-ink)" }}>
 ₹{q.total_amount.toLocaleString()} {q.currency}
                    </td>
                    <td style={{ padding: "12px 16px" }}>
                      <span style={{
 padding: "3px 8px",
 borderRadius: 12,
 fontSize: 11,
 fontWeight: 600,
 background: q.status === "paid" || q.status === "accepted" ? "#dcfce7" : "#f1f5f9",
 color: q.status === "paid" || q.status === "accepted" ? "#166534" : "#475569",
 }}>
 {q.status.toUpperCase()}
                      </span>
                    </td>
                    <td style={{ padding: "12px 16px", color: "var(--ip-faint)" }}>
 {new Date(q.created_at).toLocaleDateString()}
                    </td>
                  </tr>
 ))
 )}
            </tbody>
          </table>
        </div>
 )}

 {/* Tab: Products */}
 {activeTab === "products" && (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(280px, 1fr))", gap: 16 }}>
 {products.length === 0 ? (
            <div style={{ gridColumn: "1 / -1", padding: "40px", textAlign: "center", background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, color: "var(--ip-faint)" }}>
 No products or services in your catalogue yet. Click "+ Add Product" to set up pricing tiers.
            </div>
 ) : (
 products.map((p) => (
              <div key={p.id} style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: 20 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 10 }}>
                  <span style={{ fontSize: 11, fontWeight: 700, color: "var(--ip-primary)", background: "var(--ip-primary-soft)", padding: "2px 8px", borderRadius: 4 }}>
 {p.sku}
                  </span>
                  <span style={{ fontSize: 12, color: "var(--ip-muted)" }}>{p.category}</span>
                </div>
                <h3 style={{ fontSize: 16, fontWeight: 600, margin: "0 0 8px 0", color: "var(--ip-ink)" }}>{p.name}</h3>
                <div style={{ fontSize: 20, fontWeight: 700, color: "var(--ip-ink)", marginBottom: 6 }}>
 ₹{p.unit_price.toLocaleString()} <span style={{ fontSize: 12, fontWeight: 400, color: "var(--ip-muted)" }}>/{p.recurring_interval || "one-time"}</span>
                </div>
              </div>
 ))
 )}
        </div>
 )}

 {/* Tab: Invoices & Payments */}
 {activeTab === "invoices" && (
        <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, overflow: "hidden" }}>
          <table style={{ width: "100%", borderCollapse: "collapse", textAlign: "left", fontSize: 13 }}>
            <thead>
              <tr style={{ background: "var(--ip-paper)", borderBottom: "1px solid var(--ip-line)", color: "var(--ip-muted)" }}>
                <th style={{ padding: "12px 16px" }}>Invoice #</th>
                <th style={{ padding: "12px 16px" }}>Customer</th>
                <th style={{ padding: "12px 16px" }}>Total Amount</th>
                <th style={{ padding: "12px 16px" }}>Status</th>
                <th style={{ padding: "12px 16px" }}>Due Date</th>
                <th style={{ padding: "12px 16px" }}>Share &amp; Sign</th>
                <th style={{ padding: "12px 16px" }}>Razorpay Action</th>
              </tr>
            </thead>
            <tbody>
 {invoices.length === 0 ? (
                <tr>
                  <td colSpan={7} style={{ padding: "32px", textAlign: "center", color: "var(--ip-faint)" }}>
 No invoices generated yet.
                  </td>
                </tr>
 ) : (
 invoices.map((inv) => (
                  <tr key={inv.id} style={{ borderBottom: "1px solid #f1f5f9" }}>
                    <td style={{ padding: "12px 16px", fontWeight: 600, color: "var(--ip-ink)" }}>{inv.invoice_number}</td>
                    <td style={{ padding: "12px 16px" }}>{inv.customer_name} ({inv.customer_email})</td>
                    <td style={{ padding: "12px 16px", fontWeight: 700 }}>₹{inv.total_amount.toLocaleString()} {inv.currency}</td>
                    <td style={{ padding: "12px 16px" }}>
                      <span style={{
 padding: "3px 8px",
 borderRadius: 12,
 fontSize: 11,
 fontWeight: 600,
 background: inv.status === "paid" ? "#dcfce7" : "#fef3c7",
 color: inv.status === "paid" ? "#166534" : "#92400e",
 }}>
 {inv.status.toUpperCase()}
                      </span>
                    </td>
                    <td style={{ padding: "12px 16px", color: "var(--ip-muted)" }}>{inv.due_date || "Net 30"}</td>
                    <td style={{ padding: "12px 16px" }}>
                      <div style={{ display: "flex", gap: 6, alignItems: "center", flexWrap: "wrap" }}>
                        <button
                          onClick={() => handleShareInvoice(inv)}
                          title="Create a public link to view, sign, and download this invoice"
                          style={{ background: "var(--ip-primary-soft)", color: "var(--ip-primary)", border: "1px solid var(--ip-line-strong)", padding: "5px 10px", borderRadius: 6, fontSize: 11, fontWeight: 600, cursor: "pointer" }}
                        >
                          {inv.signed_at ? "Share Signed" : "Share & Sign"}
                        </button>
                        <a
                          href={`${API_BASE}/commerce/invoices/${inv.id}/pdf`}
                          style={{ background: "var(--ip-surface-2)", color: "var(--ip-muted)", border: "1px solid var(--ip-line-strong)", padding: "5px 10px", borderRadius: 6, fontSize: 11, fontWeight: 600, textDecoration: "none", display: "inline-block" }}
                        >
                          PDF
                        </a>
                        {inv.signed_at && (
                          <span title={`Signed by ${inv.signed_at}`} style={{ fontSize: 10, fontWeight: 700, color: "var(--ip-success)", background: "var(--ip-success-soft)", padding: "2px 6px", borderRadius: 10 }}>SIGNED</span>
                        )}
                      </div>
                      {shareMsg && <div style={{ fontSize: 11, color: "var(--ip-primary)", marginTop: 6, maxWidth: 260, wordBreak: "break-all" }}>{shareMsg}</div>}
                    </td>
                    <td style={{ padding: "12px 16px" }}>
 {inv.status !== "paid" ? (
                        <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                          <button
 onClick={() => handleOpenRazorpay(inv)}
 style={{
 background: "linear-gradient(135deg, #0c2340 0%, #1752b0 100%)",
 color: "#ffffff",
 border: "none",
 padding: "6px 12px",
 borderRadius: 6,
 fontSize: 12,
 fontWeight: 700,
 cursor: "pointer",
 display: "inline-flex",
 alignItems: "center",
 gap: 6,
 boxShadow: "0 2px 6px rgba(12, 35, 64, 0.25)",
 }}
 >
                            <span> Pay via Razorpay</span>
                          </button>
                          <button
 onClick={() => handlePayInvoiceGeneric(inv.id)}
 style={{
 background: "var(--ip-surface-2)",
 color: "var(--ip-muted)",
 border: "1px solid var(--ip-line-strong)",
 padding: "5px 10px",
 borderRadius: 6,
 fontSize: 11,
 fontWeight: 600,
 cursor: "pointer",
 }}
 >
 Manual
                          </button>
                        </div>
 ) : (
                        <span style={{ fontSize: 12, fontWeight: 650, color: "var(--ip-success)", display: "inline-flex", alignItems: "center", gap: 4 }}>
 ✓ Settled (Razorpay)
                        </span>
 )}
                    </td>
                  </tr>
 ))
 )}
            </tbody>
          </table>
        </div>
 )}

 {/* Tab: Razorpay Gateway Hub */}
 {activeTab === "razorpay" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
 {/* Status Ribbon */}
          <div style={{ background: "linear-gradient(135deg, #0c2340 0%, #081d36 100%)", borderRadius: 14, padding: "22px 28px", color: "#ffffff", display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 16 }}>
            <div>
              <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
                <span style={{ fontSize: 18, fontWeight: 800 }}>Razorpay Revenue Gateway Integration</span>
                <span style={{ background: "#3395ff", color: "#ffffff", fontSize: 11, fontWeight: 700, padding: "2px 8px", borderRadius: 999 }}>
 ACTIVE
                </span>
              </div>
              <p style={{ margin: 0, fontSize: 13, color: "var(--ip-faint)" }}>
 Multi-tenant BYO Keys active. Automated webhook verification (`X-Razorpay-Signature`), dynamic UPI links &amp; instant ledger reconciliation.
              </p>
            </div>
            <Link
 href="/settings/integrations"
 style={{
 background: "#3395ff",
 color: "#ffffff",
 padding: "8px 16px",
 borderRadius: 8,
 fontSize: 13,
 fontWeight: 700,
 textDecoration: "none",
 display: "inline-flex",
 alignItems: "center",
 gap: 6,
 }}
 >
 BYO Razorpay Vault
            </Link>
          </div>

 {/* Dual Action Forms: Payment Links & Retainer Mandates */}
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(360px, 1fr))", gap: 20 }}>
 {/* Form 1: Dynamic Hosted Payment Link */}
            <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: 24 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 12 }}>
                
                <div>
                  <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700, color: "var(--ip-ink)" }}>Dynamic Payment Link &amp; UPI QR</h3>
                  <small style={{ color: "var(--ip-muted)" }}>Creates hosted UPI, Card, Netbanking link with SMS/WhatsApp notify.</small>
                </div>
              </div>
              <form onSubmit={handleHubGenerateLink}>
                <div style={{ marginBottom: 12 }}>
                  <label style={{ display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 }}>Amount (INR)</label>
                  <input
 type="number"
 required
 value={hubAmount}
 onChange={(e) => setHubAmount(Number(e.target.value))}
 style={{ width: "100%", padding: "8px 10px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 13 }}
                  />
                </div>
                <div style={{ display: "flex", gap: 10, marginBottom: 12 }}>
                  <div style={{ flex: 1 }}>
                    <label style={{ display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 }}>Customer Name</label>
                    <input
 required
 value={hubCustomerName}
 onChange={(e) => setHubCustomerName(e.target.value)}
 style={{ width: "100%", padding: "8px 10px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 13 }}
                    />
                  </div>
                  <div style={{ flex: 1 }}>
                    <label style={{ display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 }}>Customer Email</label>
                    <input
 type="email"
 required
 value={hubCustomerEmail}
 onChange={(e) => setHubCustomerEmail(e.target.value)}
 style={{ width: "100%", padding: "8px 10px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 13 }}
                    />
                  </div>
                </div>
                <div style={{ marginBottom: 16 }}>
                  <label style={{ display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 }}>Description / Purpose</label>
                  <input
 value={hubDescription}
 onChange={(e) => setHubDescription(e.target.value)}
 style={{ width: "100%", padding: "8px 10px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 13 }}
                  />
                </div>
                <button
 type="submit"
 disabled={rzpLoading}
 style={{
 width: "100%",
 background: "linear-gradient(135deg, #0c2340 0%, #1752b0 100%)",
 color: "#ffffff",
 border: "none",
 padding: "10px",
 borderRadius: 8,
 fontWeight: 700,
 fontSize: 13,
 cursor: "pointer",
 }}
 >
 {rzpLoading ? "Generating Link..." : " Create Razorpay Payment Link"}
                </button>
              </form>

 {hubLinkResult && (
                <div style={{ marginTop: 16, padding: 14, background: "var(--ip-success-soft)", border: "1px solid var(--ip-success-soft)", borderRadius: 8 }}>
                  <div style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-success)", marginBottom: 4 }}>✓ Link Generated Successfully</div>
                  <div style={{ fontSize: 13, fontWeight: 600, color: "var(--ip-ink)", wordBreak: "break-all" }}>{hubLinkResult.short_url}</div>
                  <div style={{ marginTop: 8, display: "flex", gap: 8 }}>
                    <button
 onClick={() => navigator.clipboard.writeText(hubLinkResult.short_url)}
 style={{ background: "#166534", color: "#ffffff", border: "none", padding: "4px 10px", borderRadius: 4, fontSize: 11, fontWeight: 600, cursor: "pointer" }}
 >
 Copy Link
                    </button>
                    <a
 href={hubLinkResult.short_url}
 target="_blank"
 rel="noopener noreferrer"
 style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-success-soft)", color: "var(--ip-success)", padding: "4px 10px", borderRadius: 4, fontSize: 11, fontWeight: 600, textDecoration: "none" }}
 >
 Open checkout <UiIcon name="arrowUpRight" size={12} />
                    </a>
                  </div>
                </div>
 )}
            </div>

 {/* Form 2: Recurring Retainer Mandate */}
            <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: 24 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 12 }}>
                <span style={{ fontSize: 20 }}><UiIcon name="refresh" size={16} /></span>
                <div>
                  <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700, color: "var(--ip-ink)" }}>Recurring Retainer Mandate</h3>
                  <small style={{ color: "var(--ip-muted)" }}>Setup recurring e-mandates for monthly/annual client retainers.</small>
                </div>
              </div>
              <form onSubmit={handleHubCreateSubscription}>
                <div style={{ marginBottom: 12 }}>
                  <label style={{ display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 }}>Plan Name</label>
                  <input
 required
 value={hubSubPlan}
 onChange={(e) => setHubSubPlan(e.target.value)}
 style={{ width: "100%", padding: "8px 10px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 13 }}
                  />
                </div>
                <div style={{ display: "flex", gap: 10, marginBottom: 12 }}>
                  <div style={{ flex: 1 }}>
                    <label style={{ display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 }}>Amount per Cycle (₹)</label>
                    <input
 type="number"
 required
 value={hubSubAmount}
 onChange={(e) => setHubSubAmount(Number(e.target.value))}
 style={{ width: "100%", padding: "8px 10px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 13 }}
                    />
                  </div>
                  <div style={{ flex: 1 }}>
                    <label style={{ display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 }}>Cycle</label>
                    <select
 value={hubSubPeriod}
 onChange={(e) => setHubSubPeriod(e.target.value)}
 style={{ width: "100%", padding: "8px 10px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 13 }}
 >
                      <option value="monthly">Monthly</option>
                      <option value="yearly">Annual</option>
                      <option value="weekly">Weekly</option>
                    </select>
                  </div>
                </div>
                <div style={{ marginBottom: 16, fontSize: 12, color: "var(--ip-muted)" }}>
 Recurring Mandate authorizes 12 automatic cycles via Razorpay Subscriptions API.
                </div>
                <button
 type="submit"
 disabled={rzpLoading}
 style={{
 width: "100%",
 background: "#0c2340",
 color: "#ffffff",
 border: "none",
 padding: "10px",
 borderRadius: 8,
 fontWeight: 700,
 fontSize: 13,
 cursor: "pointer",
 }}
 >
 {rzpLoading ? "Setting Up Plan..." : " Create Subscription Mandate"}
                </button>
              </form>

 {hubSubResult && (
                <div style={{ marginTop: 16, padding: 14, background: "#f0f9ff", border: "1px solid #bae6fd", borderRadius: 8 }}>
                  <div style={{ fontSize: 12, fontWeight: 700, color: "#0369a1", marginBottom: 4 }}>✓ Subscription Mandate Initialized</div>
                  <div style={{ fontSize: 12, color: "var(--ip-ink)" }}>Subscription ID: <code>{hubSubResult.subscription_id}</code></div>
                  <div style={{ fontSize: 12, color: "var(--ip-ink)" }}>Plan ID: <code>{hubSubResult.plan_id}</code></div>
 {hubSubResult.short_url && (
                    <div style={{ marginTop: 8 }}>
                      <a
 href={hubSubResult.short_url}
 target="_blank"
 rel="noopener noreferrer"
 style={{ background: "#0284c7", color: "#ffffff", padding: "4px 10px", borderRadius: 4, fontSize: 11, fontWeight: 600, textDecoration: "none" }}
 >
 Client mandate authorization <UiIcon name="arrowUpRight" size={12} />
                      </a>
                    </div>
 )}
                </div>
 )}
            </div>
          </div>
        </div>
 )}

 {/* RAZORPAY CHECKOUT MODAL */}
 {rzpModalOpen && selectedInvoice && (
        <div style={{ position: "fixed", inset: 0, background: "rgba(12, 35, 64, 0.65)", backdropFilter: "blur(4px)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 120 }}>
          <div style={{ background: "var(--ip-surface)", padding: 0, borderRadius: 16, width: 520, maxWidth: "95vw", overflow: "hidden", boxShadow: "0 20px 40px rgba(0,0,0,0.25)" }}>
 {/* Modal Header */}
            <div style={{ background: "linear-gradient(135deg, #0c2340 0%, #1752b0 100%)", padding: "20px 24px", color: "#ffffff", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <span style={{ fontSize: 20 }}><UiIcon name="bolt" size={16} /></span>
                <div>
                  <h3 style={{ margin: 0, fontSize: 17, fontWeight: 800 }}>Razorpay Enterprise Checkout</h3>
                  <small style={{ color: "#93c5fd" }}>Invoice #{selectedInvoice.invoice_number}</small>
                </div>
              </div>
              <button
 onClick={() => setRzpModalOpen(false)}
 style={{ background: "rgba(255,255,255,0.15)", border: "none", color: "#ffffff", borderRadius: 999, width: 28, height: 28, fontSize: 16, cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center" }}
 >
 ✕
              </button>
            </div>

 {/* Modal Subnav */}
            <div style={{ display: "flex", borderBottom: "1px solid var(--ip-line)", background: "var(--ip-paper)" }}>
 {[
 { key: "checkout", label: "Instant Checkout" },
 { key: "link", label: "Hosted Link & QR" },
 { key: "subscription", label: "Recurring Mandate" },
 ].map((t) => (
                <button
 key={t.key}
 onClick={() => setRzpActiveTab(t.key as any)}
 style={{
 flex: 1,
 padding: "10px",
 border: "none",
 borderBottom: rzpActiveTab === t.key ? "2px solid #0c2340" : "2px solid transparent",
 background: "none",
 fontSize: 12,
 fontWeight: rzpActiveTab === t.key ? 700 : 500,
 color: rzpActiveTab === t.key ? "#0c2340" : "#64748b",
 cursor: "pointer",
 }}
 >
 {t.label}
                </button>
 ))}
            </div>

 {/* Modal Body */}
            <div style={{ padding: 24 }}>
 {/* Invoice Summary Card */}
              <div style={{ background: "var(--ip-paper)", border: "1px solid var(--ip-line)", borderRadius: 10, padding: "14px 18px", marginBottom: 18, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <div>
                  <div style={{ fontSize: 12, color: "var(--ip-muted)" }}>Customer</div>
                  <div style={{ fontSize: 14, fontWeight: 700, color: "var(--ip-ink)" }}>{selectedInvoice.customer_name}</div>
                  <div style={{ fontSize: 12, color: "var(--ip-muted)" }}>{selectedInvoice.customer_email}</div>
                </div>
                <div style={{ textAlign: "right" }}>
                  <div style={{ fontSize: 12, color: "var(--ip-muted)" }}>Payable Amount</div>
                  <div style={{ fontSize: 22, fontWeight: 800, color: "#0c2340" }}>
 ₹{selectedInvoice.total_amount.toLocaleString()}
                  </div>
                  <div style={{ fontSize: 11, color: "#16a34a", fontWeight: 600 }}>GST 18% Included</div>
                </div>
              </div>

 {rzpSuccessMsg && (
                <div style={{ background: "var(--ip-success-soft)", border: "1px solid var(--ip-success-soft)", padding: "12px 14px", borderRadius: 8, color: "var(--ip-success)", fontSize: 13, marginBottom: 16 }}>
 {rzpSuccessMsg}
                </div>
 )}

 {rzpErrorMsg && (
                <div style={{ background: "var(--ip-error-soft)", border: "1px solid var(--ip-error-soft)", padding: "12px 14px", borderRadius: 8, color: "var(--ip-error)", fontSize: 13, marginBottom: 16 }}>
 {rzpErrorMsg}
                </div>
 )}

 {/* Subtab 1: Instant Checkout */}
 {rzpActiveTab === "checkout" && (
                <div>
 {rzpOrder?.is_simulated ? (
                    <div style={{ background: "#fefce8", border: "1px solid #fef08a", borderRadius: 8, padding: 12, marginBottom: 16 }}>
                      <div style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12, fontWeight: 700, color: "#854d0e" }}>
                        <span> Sandbox Simulation Mode Active</span>
                      </div>
                      <p style={{ margin: "4px 0 0 0", fontSize: 11.5, color: "#713f12" }}>
 This tenant is using development test keys. Clicking below will execute signature verification and instantly settle this invoice in the financial ledger.
                      </p>
                    </div>
 ) : (
                    <div style={{ background: "var(--ip-success-soft)", border: "1px solid var(--ip-success-soft)", borderRadius: 8, padding: 12, marginBottom: 16 }}>
                      <div style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-success)" }}>
 Live BYO Razorpay Keys Connected
                      </div>
                      <p style={{ margin: "4px 0 0 0", fontSize: 11.5, color: "var(--ip-success)" }}>
 Ready to open the standard Razorpay checkout modal (UPI, RuPay, Visa, Netbanking).
                      </p>
                    </div>
 )}

                  <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
 {rzpOrder?.is_simulated ? (
                      <button
 onClick={handleSimulatedPayment}
 disabled={rzpLoading || !!rzpSuccessMsg}
 style={{
 background: rzpSuccessMsg ? "#10b981" : "linear-gradient(135deg, #0c2340 0%, #1752b0 100%)",
 color: "#ffffff",
 border: "none",
 padding: "12px",
 borderRadius: 8,
 fontWeight: 700,
 fontSize: 14,
 cursor: rzpSuccessMsg ? "default" : "pointer",
 display: "flex",
 justifyContent: "center",
 alignItems: "center",
 gap: 8,
 }}
 >
 {rzpLoading ? "Verifying..." : rzpSuccessMsg ? "✓ Settled in Ledger" : ` Authorize & Settle ₹${selectedInvoice.total_amount.toLocaleString()}`}
                      </button>
 ) : (
                      <button
 onClick={handleLiveCheckout}
 disabled={rzpLoading || !!rzpSuccessMsg}
 style={{
 background: "linear-gradient(135deg, #0c2340 0%, #1752b0 100%)",
 color: "#ffffff",
 border: "none",
 padding: "12px",
 borderRadius: 8,
 fontWeight: 700,
 fontSize: 14,
 cursor: "pointer",
 }}
 >
 Launch Razorpay Checkout
                      </button>
 )}
                  </div>
                </div>
 )}

 {/* Subtab 2: Hosted Payment Link & QR */}
 {rzpActiveTab === "link" && (
                <div>
                  <p style={{ margin: "0 0 14px 0", fontSize: 13, color: "var(--ip-muted)" }}>
 Generate a Razorpay hosted payment link with instant UPI QR code. The client can pay via Google Pay, PhonePe, Paytm, or Cards.
                  </p>
 {!generatedLinkData ? (
                    <button
 onClick={handleGenerateInvoiceLink}
 disabled={rzpLoading}
 style={{
 width: "100%",
 background: "#0c2340",
 color: "#ffffff",
 border: "none",
 padding: "10px",
 borderRadius: 8,
 fontWeight: 700,
 fontSize: 13,
 cursor: "pointer",
 }}
 >
 {rzpLoading ? "Generating Link..." : " Generate Dynamic Link"}
                    </button>
 ) : (
                    <div style={{ background: "var(--ip-paper)", border: "1px solid var(--ip-line-strong)", borderRadius: 8, padding: 14 }}>
                      <div style={{ fontSize: 12, fontWeight: 700, color: "#0c2340", marginBottom: 6 }}>Hosted Payment URL</div>
                      <div style={{ fontSize: 13, fontWeight: 600, color: "#2563eb", wordBreak: "break-all", marginBottom: 12 }}>
 {generatedLinkData.short_url}
                      </div>
                      <div style={{ display: "flex", gap: 8 }}>
                        <button
 onClick={() => navigator.clipboard.writeText(generatedLinkData.short_url)}
 style={{ background: "#0c2340", color: "#fff", border: "none", padding: "6px 12px", borderRadius: 6, fontSize: 12, fontWeight: 600, cursor: "pointer" }}
 >
 Copy Link
                        </button>
                        <a
 href={generatedLinkData.short_url}
 target="_blank"
 rel="noopener noreferrer"
 style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line-strong)", color: "var(--ip-ink)", padding: "6px 12px", borderRadius: 6, fontSize: 12, fontWeight: 600, textDecoration: "none" }}
 >
 Open link <UiIcon name="arrowUpRight" size={12} />
                        </a>
                      </div>
                    </div>
 )}
                </div>
 )}

 {/* Subtab 3: Recurring Retainer Mandate */}
 {rzpActiveTab === "subscription" && (
                <div>
                  <p style={{ margin: "0 0 14px 0", fontSize: 13, color: "var(--ip-muted)" }}>
 Convert this invoice into a 12-month recurring mandate plan for continuous retainer billing.
                  </p>
 {!generatedSubData ? (
                    <button
 onClick={handleCreateInvoiceSubscription}
 disabled={rzpLoading}
 style={{
 width: "100%",
 background: "#0c2340",
 color: "#ffffff",
 border: "none",
 padding: "10px",
 borderRadius: 8,
 fontWeight: 700,
 fontSize: 13,
 cursor: "pointer",
 }}
 >
 {rzpLoading ? "Creating Retainer..." : " Setup 12-Month Mandate"}
                    </button>
 ) : (
                    <div style={{ background: "#f0f9ff", border: "1px solid #bae6fd", borderRadius: 8, padding: 14 }}>
                      <div style={{ fontSize: 12, fontWeight: 700, color: "#0369a1", marginBottom: 4 }}>✓ Retainer Mandate Created</div>
                      <div style={{ fontSize: 12, color: "var(--ip-ink)" }}>Subscription ID: <code>{generatedSubData.subscription_id}</code></div>
 {generatedSubData.short_url && (
                        <div style={{ marginTop: 10 }}>
                          <a
 href={generatedSubData.short_url}
 target="_blank"
 rel="noopener noreferrer"
 style={{ background: "#0284c7", color: "#ffffff", padding: "6px 12px", borderRadius: 6, fontSize: 12, fontWeight: 600, textDecoration: "none" }}
 >
 Send mandate authorization to client <UiIcon name="arrowUpRight" size={12} />
                          </a>
                        </div>
 )}
                    </div>
 )}
                </div>
 )}
            </div>
          </div>
        </div>
 )}

 {/* Create Product Modal */}
 {modalOpen === "product" && (
        <div style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.5)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 100 }}>
          <div style={{ background: "var(--ip-surface)", padding: 28, borderRadius: 12, width: 420 }}>
            <h3 style={{ margin: "0 0 16px 0", fontSize: 18, fontWeight: 700 }}>Add Product to Catalogue</h3>
            <form onSubmit={handleCreateProduct}>
              <div style={{ marginBottom: 12 }}>
                <label style={{ display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 }}>Product/Service Name</label>
                <input required value={prodName} onChange={(e) => setProdName(e.target.value)} style={{ width: "100%", padding: "8px 10px", border: "1px solid var(--ip-line-strong)", borderRadius: 6 }} placeholder="Enterprise Lead Generation" />
              </div>
              <div style={{ marginBottom: 12 }}>
                <label style={{ display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 }}>SKU</label>
                <input required value={prodSku} onChange={(e) => setProdSku(e.target.value)} style={{ width: "100%", padding: "8px 10px", border: "1px solid var(--ip-line-strong)", borderRadius: 6 }} placeholder="GTM-SERV-01" />
              </div>
              <div style={{ display: "flex", gap: 10, marginBottom: 16 }}>
                <div style={{ flex: 1 }}>
                  <label style={{ display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 }}>Unit Price (₹)</label>
                  <input type="number" required value={prodPrice} onChange={(e) => setProdPrice(Number(e.target.value))} style={{ width: "100%", padding: "8px 10px", border: "1px solid var(--ip-line-strong)", borderRadius: 6 }} />
                </div>
                <div style={{ flex: 1 }}>
                  <label style={{ display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 }}>Billing Cycle</label>
                  <select value={prodRecurring} onChange={(e) => setProdRecurring(e.target.value)} style={{ width: "100%", padding: "8px 10px", border: "1px solid var(--ip-line-strong)", borderRadius: 6 }}>
                    <option value="month">Monthly</option>
                    <option value="year">Annual</option>
                    <option value="none">One-Time</option>
                  </select>
                </div>
              </div>
              <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
                <button type="button" className="secondary" onClick={() => setModalOpen(null)} style={{ padding: "8px 14px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, background: "var(--ip-surface)", color: "var(--ip-ink)", fontWeight: 500, cursor: "pointer" }}>Cancel</button>
                <button type="submit" style={{ padding: "8px 16px", border: "none", borderRadius: 6, background: "#0c2340", color: "#fff", fontWeight: 600, cursor: "pointer" }}>Save Product</button>
              </div>
            </form>
          </div>
        </div>
 )}

 {/* Create Quote Modal */}
 {modalOpen === "quote" && (
        <div style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.5)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 100 }}>
          <div style={{ background: "var(--ip-surface)", padding: 28, borderRadius: 12, width: 460 }}>
            <h3 style={{ margin: "0 0 16px 0", fontSize: 18, fontWeight: 700 }}>Generate CPQ Quote</h3>
            <form onSubmit={handleCreateQuote}>
              <div style={{ marginBottom: 12 }}>
                <label style={{ display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 }}>Quote Title</label>
                <input required value={quoteTitle} onChange={(e) => setQuoteTitle(e.target.value)} style={{ width: "100%", padding: "8px 10px", border: "1px solid var(--ip-line-strong)", borderRadius: 6 }} placeholder="Growth Retainer Q1" />
              </div>
              <div style={{ display: "flex", gap: 10, marginBottom: 12 }}>
                <div style={{ flex: 1 }}>
                  <label style={{ display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 }}>Customer Name</label>
                  <input required value={customerName} onChange={(e) => setCustomerName(e.target.value)} style={{ width: "100%", padding: "8px 10px", border: "1px solid var(--ip-line-strong)", borderRadius: 6 }} placeholder="Acme Inc" />
                </div>
                <div style={{ flex: 1 }}>
                  <label style={{ display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 }}>Customer Email</label>
                  <input type="email" required value={customerEmail} onChange={(e) => setCustomerEmail(e.target.value)} style={{ width: "100%", padding: "8px 10px", border: "1px solid var(--ip-line-strong)", borderRadius: 6 }} placeholder="sales@acme.com" />
                </div>
              </div>
              <div style={{ marginBottom: 12 }}>
                <label style={{ display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 }}>Select Product Tier</label>
                <select value={selectedProductId} onChange={(e) => setSelectedProductId(e.target.value)} style={{ width: "100%", padding: "8px 10px", border: "1px solid var(--ip-line-strong)", borderRadius: 6 }}>
                  <option value="">Custom Package</option>
 {products.map((p) => (
                    <option key={p.id} value={p.id}>{p.name} - ₹{p.unit_price}/{p.recurring_interval || "one-time"}</option>
 ))}
                </select>
              </div>
              <div style={{ display: "flex", gap: 10, marginBottom: 16 }}>
                <div style={{ flex: 1 }}>
                  <label style={{ display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 }}>Quantity</label>
                  <input type="number" min="1" value={quantity} onChange={(e) => setQuantity(Number(e.target.value))} style={{ width: "100%", padding: "8px 10px", border: "1px solid var(--ip-line-strong)", borderRadius: 6 }} />
                </div>
                <div style={{ flex: 1 }}>
                  <label style={{ display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 }}>Discount (%)</label>
                  <input type="number" min="0" max="100" value={discountPct} onChange={(e) => setDiscountPct(Number(e.target.value))} style={{ width: "100%", padding: "8px 10px", border: "1px solid var(--ip-line-strong)", borderRadius: 6 }} />
                </div>
              </div>
              <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
                <button type="button" className="secondary" onClick={() => setModalOpen(null)} style={{ padding: "8px 14px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, background: "var(--ip-surface)", color: "var(--ip-ink)", fontWeight: 500, cursor: "pointer" }}>Cancel</button>
                <button type="submit" style={{ padding: "8px 16px", border: "none", borderRadius: 6, background: "#0c2340", color: "#fff", fontWeight: 600, cursor: "pointer" }}>Generate Quote</button>
              </div>
            </form>
          </div>
        </div>
 )}

      {/* AR Aging & Multi-Currency Exchange Rates */}
      <div style={{ marginTop: 24, background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: 20 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10, flexWrap: "wrap", gap: 10 }}>
          <h3 style={{ fontSize: 16, fontWeight: 700, margin: 0 }}>Accounts Receivable Aging &amp; Multi-Currency Rates</h3>
          <button
            type="button"
            onClick={async () => {
              const [arRes, fxRes] = await Promise.all([
                fetch(`${API_BASE}/commerce/ar-aging`, { headers, credentials: "include" }),
                fetch(`${API_BASE}/commerce/exchange-rates?base=INR`, { headers, credentials: "include" }),
              ]);
              if (arRes.ok) setArAging(await arRes.json());
              if (fxRes.ok) setFxRates((await fxRes.json()).rates_vs_inr || null);
            }}
            style={{ fontSize: 12, padding: "6px 12px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", background: "var(--ip-paper)", fontWeight: 600, cursor: "pointer" }}
          >
            Load AR Aging &amp; FX Rates
          </button>
        </div>
        {arAging && (
          <div style={{ fontSize: 13, color: "var(--ip-ink)", marginBottom: 6 }}>
            Unpaid Invoices: <strong>{arAging.unpaid_count}</strong> · Total Outstanding: <strong>₹{arAging.total_outstanding}</strong>
          </div>
        )}
        {fxRates && (
          <div style={{ fontSize: 12, color: "var(--ip-muted)" }}>
            FX vs INR: {Object.entries(fxRates).map(([k, v]) => `${k}: ${v}`).join(" · ")}
          </div>
        )}
      </div>
    </div>
 );
}
