"use client";

import { use, useEffect, useRef, useState, type CSSProperties } from "react";
import ProductWorkspace, { useProduct } from "../../../../components/product-workspace";
import UiIcon from "../../../../components/ui-icon";
import {
  deleteProductDocument,
  fetchProductDocuments,
  updateProduct,
  uploadProductDocument,
  type Product,
  type ProductDocument,
} from "../../../../lib/products";

const ACCEPTED_DOCUMENTS = ".pdf,.docx,.txt,.md,.markdown,.csv";

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function ProductProfile() {
  const product = useProduct();
  const [name, setName] = useState(product.name);
  const [shortDescription, setShortDescription] = useState(product.short_description ?? "");
  const [description, setDescription] = useState(product.description ?? "");
  const [valueProposition, setValueProposition] = useState(product.value_proposition ?? "");
  const [productContext, setProductContext] = useState(product.product_context ?? "");
  const [industries, setIndustries] = useState((product.target_industries ?? []).join(", "));
  const [logoUrl, setLogoUrl] = useState(product.logo_url ?? "");
  const [primaryColor, setPrimaryColor] = useState(product.primary_color ?? "#dc2626");

  const [saving, setSaving] = useState(false);
  const [saveMessage, setSaveMessage] = useState("");
  const [error, setError] = useState("");

  const [documents, setDocuments] = useState<ProductDocument[]>([]);
  const [documentsLoading, setDocumentsLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [documentError, setDocumentError] = useState("");
  const fileInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    setName(product.name);
    setShortDescription(product.short_description ?? "");
    setDescription(product.description ?? "");
    setValueProposition(product.value_proposition ?? "");
    setProductContext(product.product_context ?? "");
    setIndustries((product.target_industries ?? []).join(", "));
    setLogoUrl(product.logo_url ?? "");
    setPrimaryColor(product.primary_color ?? "#dc2626");
    setSaveMessage("");
  }, [product.id]);

  useEffect(() => {
    setDocumentsLoading(true);
    fetchProductDocuments(product.id)
      .then(setDocuments)
      .catch((e: Error) => setDocumentError(e.message))
      .finally(() => setDocumentsLoading(false));
  }, [product.id]);

  async function handleSave(event: React.FormEvent) {
    event.preventDefault();
    setSaving(true);
    setError("");
    setSaveMessage("");
    try {
      const updated: Product = await updateProduct(product.id, {
        name: name.trim(),
        short_description: shortDescription.trim() || null,
        description: description.trim() || null,
        value_proposition: valueProposition.trim() || null,
        product_context: productContext.trim() || null,
        target_industries: industries
          .split(",")
          .map((value) => value.trim())
          .filter(Boolean),
        logo_url: logoUrl.trim() || null,
        primary_color: primaryColor.trim() || null,
      });
      setName(updated.name);
      setSaveMessage("Product profile saved.");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not save the product profile.");
    } finally {
      setSaving(false);
    }
  }

  async function handleUpload(file: File | undefined) {
    if (!file) return;
    setUploading(true);
    setDocumentError("");
    try {
      const created = await uploadProductDocument(product.id, file);
      setDocuments((prev) => [...prev, created]);
      if (fileInput.current) fileInput.current.value = "";
    } catch (err: unknown) {
      setDocumentError(err instanceof Error ? err.message : "Could not upload the document.");
    } finally {
      setUploading(false);
    }
  }

  async function handleDelete(document: ProductDocument) {
    setDocumentError("");
    try {
      await deleteProductDocument(product.id, document.id);
      setDocuments((prev) => prev.filter((item) => item.id !== document.id));
    } catch (err: unknown) {
      setDocumentError(err instanceof Error ? err.message : "Could not remove the document.");
    }
  }

  const fieldLabel: CSSProperties = {
    display: "block",
    fontSize: 12,
    fontWeight: 700,
    color: "var(--ip-ink)",
    marginBottom: 4,
  };
  const fieldHint: CSSProperties = {
    display: "block",
    fontSize: 11,
    fontWeight: 400,
    color: "var(--muted)",
    marginTop: 2,
    marginBottom: 6,
  };
  const inputStyle: CSSProperties = {
    width: "100%",
    padding: "9px 11px",
    border: "1px solid var(--ip-line-strong)",
    borderRadius: 8,
    fontSize: 13,
    background: "var(--ip-surface)",
  };
  const cardStyle: CSSProperties = {
    background: "var(--surface)",
    border: "1px solid var(--border)",
    borderRadius: 14,
    padding: 22,
    boxShadow: "var(--shadow-sm)",
  };

  return (
    <>
      <div className="page-heading">
        <div>
          <p className="eyebrow">PRODUCT PROFILE</p>
          <h1>Define {product.name}</h1>
          <p style={{ margin: "4px 0 0", color: "var(--muted)", fontSize: 13, maxWidth: 760 }}>
            This is the source of truth for this product. Outreach, company research and
            opportunity scoring use these details and the text extracted from its documents.
          </p>
        </div>
        <span
          style={{
            fontSize: 12,
            fontWeight: 600,
            color: "var(--ip-muted)",
            background: "var(--ip-surface-2)",
            border: "1px solid var(--ip-line)",
            borderRadius: 999,
            padding: "5px 12px",
          }}
        >
          /{product.slug}
        </span>
      </div>

      {error && <div role="alert" className="alert" style={{ marginBottom: 16 }}>{error}</div>}

      <form onSubmit={handleSave} style={{ ...cardStyle, marginBottom: 20 }}>
        <div className="profile-grid" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: 16 }}>
          <label style={{ gridColumn: "1 / -1" }}>
            <span style={fieldLabel}>Product name</span>
            <input
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              style={inputStyle}
            />
          </label>

          <label style={{ gridColumn: "1 / -1" }}>
            <span style={fieldLabel}>One-line summary</span>
            <span style={fieldHint}>What it is, in a sentence a busy buyer would repeat.</span>
            <input
              value={shortDescription}
              onChange={(e) => setShortDescription(e.target.value)}
              maxLength={500}
              placeholder="e.g. Digital inspection for commercial vehicle yards"
              style={inputStyle}
            />
          </label>

          <label style={{ gridColumn: "1 / -1" }}>
            <span style={fieldLabel}>Description</span>
            <span style={fieldHint}>What the product does, who it serves and the outcome it delivers.</span>
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              rows={4}
              placeholder="Describe the product, its capabilities and the business outcome."
              style={{ ...inputStyle, resize: "vertical" }}
            />
          </label>

          <label>
            <span style={fieldLabel}>Value proposition</span>
            <span style={fieldHint}>The measurable promise used when positioning it.</span>
            <textarea
              value={valueProposition}
              onChange={(e) => setValueProposition(e.target.value)}
              rows={4}
              placeholder="e.g. Cut inspection turnaround by 40% with auditable digital checklists."
              style={{ ...inputStyle, resize: "vertical" }}
            />
          </label>

          <label>
            <span style={fieldLabel}>Positioning and context</span>
            <span style={fieldHint}>Categories, differentiators, pricing model, proof points.</span>
            <textarea
              value={productContext}
              onChange={(e) => setProductContext(e.target.value)}
              rows={4}
              placeholder="Where it sits in the market, how it is sold and what makes it credible."
              style={{ ...inputStyle, resize: "vertical" }}
            />
          </label>

          <label>
            <span style={fieldLabel}>Target industries</span>
            <span style={fieldHint}>Comma separated. Used for ICP matching and dashboard segmentation.</span>
            <input
              value={industries}
              onChange={(e) => setIndustries(e.target.value)}
              placeholder="Automotive, Manufacturing, Logistics"
              style={inputStyle}
            />
          </label>

          <div>
            <span style={fieldLabel}>Brand colour</span>
            <span style={fieldHint}>Accent used across the product workspace.</span>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <input
                type="color"
                value={/^#[0-9a-fA-F]{6}$/.test(primaryColor) ? primaryColor : "#dc2626"}
                onChange={(e) => setPrimaryColor(e.target.value)}
                style={{ width: 40, height: 38, padding: 2, border: "1px solid var(--ip-line-strong)", borderRadius: 8, background: "var(--ip-surface)" }}
              />
              <input
                value={primaryColor}
                onChange={(e) => setPrimaryColor(e.target.value)}
                placeholder="#dc2626"
                style={inputStyle}
              />
            </div>
          </div>

          <label style={{ gridColumn: "1 / -1" }}>
            <span style={fieldLabel}>Logo URL</span>
            <span style={fieldHint}>Optional. A hosted image shown in the product header.</span>
            <input
              value={logoUrl}
              onChange={(e) => setLogoUrl(e.target.value)}
              placeholder="https://…"
              style={inputStyle}
            />
          </label>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 12, marginTop: 18 }}>
          <button type="submit" disabled={saving} style={{ padding: "9px 20px", fontSize: 13 }}>
            {saving ? "Saving…" : "Save product profile"}
          </button>
          {saveMessage && <span style={{ fontSize: 12, color: "#059669", fontWeight: 600 }}>✓ {saveMessage}</span>}
        </div>
      </form>

      <section style={cardStyle} aria-labelledby="product-documents-heading">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}>
          <div>
            <h2 id="product-documents-heading" style={{ margin: 0, fontSize: 17, color: "var(--ip-ink)" }}>
              Product documents
            </h2>
            <p style={{ margin: "4px 0 0", fontSize: 13, color: "var(--muted)", maxWidth: 620 }}>
              Add datasheets, capability decks, specifications or case studies. Text is extracted
              once and included as product context; scans without a text layer are kept but not indexed.
            </p>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <input
              ref={fileInput}
              type="file"
              accept={ACCEPTED_DOCUMENTS}
              onChange={(e) => handleUpload(e.target.files?.[0])}
              disabled={uploading}
              style={{ fontSize: 12, maxWidth: 240 }}
              aria-label="Attach a product document"
            />
            {uploading && <span style={{ fontSize: 12, color: "var(--muted)" }}>Uploading…</span>}
          </div>
        </div>

        {documentError && (
          <div role="alert" className="alert" style={{ marginTop: 14 }}>{documentError}</div>
        )}

        <div style={{ marginTop: 16 }}>
          {documentsLoading ? (
            <p style={{ fontSize: 13, color: "var(--muted)" }}>Loading documents…</p>
          ) : documents.length === 0 ? (
            <div className="empty-state" style={{ padding: "26px 18px", textAlign: "center" }}>
              <p style={{ margin: 0, fontWeight: 600, color: "var(--ip-ink)" }}>No documents attached yet</p>
              <small style={{ color: "var(--muted)" }}>
                PDF, DOCX, TXT, Markdown or CSV up to 10 MB.
              </small>
            </div>
          ) : (
            <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: 8 }}>
              {documents.map((document) => (
                <li
                  key={document.id}
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    gap: 12,
                    padding: "10px 14px",
                    border: "1px solid var(--ip-line)",
                    borderRadius: 10,
                    background: "var(--ip-paper)",
                  }}
                >
                  <div style={{ minWidth: 0 }}>
                    <strong style={{ fontSize: 13, color: "var(--ip-ink)", display: "block", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {document.filename}
                    </strong>
                    <small style={{ fontSize: 11, color: "var(--muted)" }}>
                      {formatBytes(document.size_bytes)} ·{" "}
                      {document.has_extracted_text
                        ? `${document.extracted_characters.toLocaleString()} characters indexed`
                        : "No text layer found"}
                    </small>
                  </div>
                  <button
                    type="button"
                    className="secondary"
                    onClick={() => handleDelete(document)}
                    title={`Remove ${document.filename}`}
                    style={{ fontSize: 12, padding: "6px 10px", display: "inline-flex", alignItems: "center", gap: 5 }}
                  >
                    <UiIcon name="x" size={13} /> Remove
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>
    </>
  );
}

export default function ProductProfilePage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = use(params);
  return (
    <ProductWorkspace slug={slug} section="profile">
      <ProductProfile />
    </ProductWorkspace>
  );
}
