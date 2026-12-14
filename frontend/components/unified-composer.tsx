"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { getApiBase } from "../lib/api-config";
import { useAuth } from "../lib/auth-context";

const API_BASE = getApiBase();

export interface ComposerConversation {
  id: string;
  channel: string;
  subject?: string | null;
  lead_id?: string | null;
  lead_name?: string | null;
  lead_email?: string | null;
  lead_phone?: string | null;
  messages?: { direction?: string; created_at?: string; body?: string }[];
}

interface ChannelCap { channel: string; connected?: boolean; capabilities?: string[] }

interface Props {
  conversation: ComposerConversation;
  channelCaps?: ChannelCap[];
  onSent?: () => void;
  /** External text injection (e.g. "use draft" buttons elsewhere on the page).
   *  Pass a new object identity each time to trigger injection. */
  injectText?: { text: string; nonce: number } | null;
}

type Mode = "message" | "note" | "voice";

const REPLY_CHANNELS = ["email", "whatsapp", "sms", "messenger", "instagram", "web_chat"];
const CHANNEL_LABEL: Record<string, string> = {
  email: "Email", whatsapp: "WhatsApp", sms: "SMS", messenger: "Messenger",
  instagram: "Instagram", web_chat: "Web chat", voice: "Voice", note: "Internal note",
};

// GSM-7 default alphabet (basic charset) for SMS segment math.
const GSM7 = new Set("@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà");
function smsStats(text: string) {
  const gsm = [...text].every(ch => GSM7.has(ch));
  const len = text.length;
  const single = gsm ? 160 : 70;
  const multi = gsm ? 153 : 67;
  const segments = len === 0 ? 0 : len <= single ? 1 : Math.ceil(len / multi);
  return { encoding: gsm ? "GSM-7" : "UCS-2", length: len, segments, limit: single };
}

function draftKey(convId: string, channel: string, mode: Mode) {
  return `ip-draft:${convId}:${channel}:${mode}`;
}
function loadDraft(key: string): string {
  try { return localStorage.getItem(key) || ""; } catch { return ""; }
}
function saveDraft(key: string, value: string) {
  try {
    if (value) localStorage.setItem(key, value);
    else localStorage.removeItem(key);
  } catch { /* storage full/blocked — drafts are best-effort */ }
}

/**
 * Unified multi-channel composer for the omnichannel workspace.
 * Real sends only: replies go through /api/inbox/{id}/messages (which
 * enforces consent, provider capability, WhatsApp window and suppression),
 * notes through /api/inbox/{id}/notes (never a provider), voice through
 * /api/telephony/calls/dial (policy-enforced click-to-call).
 */
export default function UnifiedComposer({ conversation, channelCaps = [], onSent, injectText }: Props) {
  const { fetchWithAuth } = useAuth();
  const conv = conversation;
  const [mode, setMode] = useState<Mode>("message");
  const [channel, setChannel] = useState<string>(conv.channel);
  const [body, setBody] = useState("");
  const [subject, setSubject] = useState("");
  const [cc, setCc] = useState("");
  const [bcc, setBcc] = useState("");
  const [templateName, setTemplateName] = useState("");
  const [templateLang, setTemplateLang] = useState("en");
  const [templateParams, setTemplateParams] = useState("");
  const [useTemplate, setUseTemplate] = useState(false);
  const [attachments, setAttachments] = useState<{ id: string; name: string }[]>([]);
  const [uploading, setUploading] = useState(false);
  const [sending, setSending] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [aiDrafting, setAiDrafting] = useState(false);
  const [voiceNumber, setVoiceNumber] = useState("");
  const [voiceFrom, setVoiceFrom] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);
  const bodyRef = useRef(body);
  bodyRef.current = body;

  const capsFor = useCallback((ch: string) =>
    channelCaps.find(c => c.channel === ch), [channelCaps]);

  // ---- WhatsApp 24h window (deterministic from thread) -----------------
  const lastInbound = useMemo(() => {
    const msgs = conv.messages || [];
    let latest: string | null = null;
    for (const m of msgs) {
      if (m.direction === "inbound" && m.created_at &&
          (!latest || m.created_at > latest)) latest = m.created_at;
    }
    return latest;
  }, [conv.messages]);
  const windowOpen = useMemo(() => {
    if (channel !== "whatsapp") return true;
    if (!lastInbound) return true; // server/Meta decides; may reject 131047
    return Date.now() - new Date(lastInbound).getTime() < 24 * 3600 * 1000;
  }, [channel, lastInbound]);

  // ---- Draft autosave ---------------------------------------------------
  const key = draftKey(conv.id, mode === "message" ? channel : mode, mode);
  const keyRef = useRef(key);
  useEffect(() => { keyRef.current = key; }, [key]);
  useEffect(() => {
    // Restore draft whenever conversation/channel/mode changes.
    setBody(loadDraft(key));
    setSubject(""); setCc(""); setBcc(""); setTemplateName("");
    setTemplateParams(""); setAttachments([]); setUseTemplate(false);
    setNotice(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [conv.id, channel, mode]);
  useEffect(() => {
    const t = setTimeout(() => saveDraft(keyRef.current, bodyRef.current), 400);
    return () => clearTimeout(t);
  }, [body]);

  // External injections (draft shortcuts) overwrite the body once per nonce.
  const lastNonce = useRef(0);
  useEffect(() => {
    if (injectText && injectText.nonce !== lastNonce.current) {
      lastNonce.current = injectText.nonce;
      setBody(injectText.text);
    }
  }, [injectText]);

  const resetDraft = () => {
    setBody(""); saveDraft(keyRef.current, "");
  };

  // ---- Actions -----------------------------------------------------------
  const resolveConversationId = async (): Promise<string> => {
    if (channel === conv.channel) return conv.id;
    if (!conv.lead_id) {
      throw new Error("This conversation has no linked lead — link a customer before switching channels.");
    }
    const res = await fetchWithAuth(`${API_BASE}/api/inbox/for-channel`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ channel, lead_id: conv.lead_id }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || "Could not open a conversation on this channel.");
    }
    const detail = await res.json();
    return detail.id;
  };

  const sendAiDraft = async () => {
    setAiDrafting(true);
    try {
      const res = await fetchWithAuth(`${API_BASE}/api/inbox/${conv.id}/draft`, { method: "POST" });
      if (!res.ok) throw new Error("AI draft unavailable");
      const data = await res.json();
      if (data.body) setBody(data.body);
    } catch {
      setNotice("AI drafting is unavailable right now.");
    } finally {
      setAiDrafting(false);
      setTimeout(() => setNotice(null), 4000);
    }
  };

  const uploadFile = async (file: File) => {
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await fetchWithAuth(`${API_BASE}/attachments/upload`, {
        method: "POST", body: fd,
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Upload failed");
      }
      const att = await res.json();
      setAttachments(prev => [...prev, { id: att.id, name: att.filename_safe }]);
    } catch (e: any) {
      setNotice(e.message || "Attachment upload failed.");
    } finally {
      setUploading(false);
      setTimeout(() => setNotice(null), 4000);
    }
  };

  const handleSend = async (e?: React.FormEvent) => {
    e?.preventDefault();
    if (sending || uploading) return;
    if (mode === "voice") { await handleVoiceCall(); return; }
    if (!body.trim()) return;
    if (channel === "whatsapp" && !windowOpen && !useTemplate) {
      setNotice("WhatsApp's 24-hour window has closed — send an approved template instead.");
      setTimeout(() => setNotice(null), 5000);
      return;
    }
    setSending(true);
    setNotice(null);
    try {
      if (mode === "note") {
        const res = await fetchWithAuth(`${API_BASE}/api/inbox/${conv.id}/notes`, {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ body: body.trim() }),
        });
        if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || "Note failed");
      } else {
        const targetId = await resolveConversationId();
        const payload: Record<string, unknown> = { body: body.trim() };
        if (channel === "email") {
          payload.subject = subject.trim() || conv.subject || undefined;
          const ccList = cc.split(",").map(s => s.trim()).filter(Boolean);
          const bccList = bcc.split(",").map(s => s.trim()).filter(Boolean);
          if (ccList.length) payload.cc = ccList;
          if (bccList.length) payload.bcc = bccList;
          if (attachments.length) payload.attachment_ids = attachments.map(a => a.id);
        } else if (channel === "whatsapp" && useTemplate) {
          payload.template_name = templateName.trim();
          payload.template_language = templateLang;
          const params = templateParams.split(",").map(s => s.trim()).filter(Boolean);
          if (params.length) {
            payload.template_components = [{
              type: "body",
              parameters: params.map(p => ({ type: "text", text: p })),
            }];
          }
        }
        const res = await fetchWithAuth(`${API_BASE}/api/inbox/${targetId}/messages`, {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          throw new Error(err.detail || "Send failed");
        }
      }
      resetDraft();
      setAttachments([]);
      setNotice(mode === "note" ? "Internal note saved." : "Message sent.");
      onSent?.();
    } catch (err: any) {
      setNotice(err.message || "Could not send. Your draft is preserved.");
    } finally {
      setSending(false);
      setTimeout(() => setNotice(null), 5000);
    }
  };

  const handleVoiceCall = async () => {
    const to = voiceNumber.trim() || conv.lead_phone || "";
    if (!to) { setNotice("Select or enter a destination number."); return; }
    setSending(true);
    setNotice(null);
    try {
      const res = await fetchWithAuth(`${API_BASE}/api/telephony/calls/dial`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          to_number: to,
          from_number: voiceFrom.trim() || undefined,
          lead_id: conv.lead_id || undefined,
          idempotency_key: `composer-${conv.id}-${Date.now()}`,
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Call could not be started");
      }
      setNotice("Call initiated — answer in the softphone dock.");
      onSent?.();
    } catch (err: any) {
      setNotice(err.message || "Call failed.");
    } finally {
      setSending(false);
      setTimeout(() => setNotice(null), 6000);
    }
  };

  const onKeyDown = (e: React.KeyboardEvent) => {
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
      e.preventDefault();
      void handleSend();
    }
  };

  const sms = smsStats(body);
  const cap = capsFor(channel);
  const channelConnected = channel === "email" || channel === "web_chat"
    ? true : !!cap?.connected;
  const supported = mode === "note" || mode === "voice" || REPLY_CHANNELS.includes(channel);

  const modeBtn = (m: Mode, label: string) => (
    <button key={m} type="button" onClick={() => setMode(m)}
      style={{
        padding: "4px 10px", borderRadius: 6, fontSize: 11.5, fontWeight: 700,
        border: mode === m ? "1px solid var(--ip-primary)" : "1px solid var(--ip-line)",
        background: mode === m ? "var(--ip-primary-soft)" : "transparent",
        color: mode === m ? "var(--ip-primary)" : "var(--ip-muted)",
        cursor: "pointer",
      }}>{label}</button>
  );

  return (
    <form onSubmit={handleSend}
      style={{
        padding: "14px 18px", borderTop: "1px solid var(--ip-surface-2)",
        background: mode === "note" ? "var(--ip-warning-soft, #fffbeb)" : "var(--ip-surface)",
        borderLeft: mode === "note" ? "3px solid #d97706" : "none",
      }}>
      {/* Mode + channel selectors */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8, marginBottom: 10 }}>
        <div style={{ display: "flex", gap: 4 }}>
          {modeBtn("message", "Reply")}
          {modeBtn("note", "📝 Note")}
          {modeBtn("voice", "📞 Call")}
        </div>
        {mode === "message" && (
          <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <span style={{ fontSize: 11, fontWeight: 700, color: "var(--ip-muted)" }}>CHANNEL:</span>
            <select value={channel} onChange={e => setChannel(e.target.value)}
              style={{ padding: "4px 8px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 12, fontWeight: 700, background: "var(--ip-surface)" }}>
              {REPLY_CHANNELS.filter(ch => ch === conv.channel || capsFor(ch)?.connected !== false)
                .map(ch => <option key={ch} value={ch}>{CHANNEL_LABEL[ch] || ch}</option>)}
              {!REPLY_CHANNELS.includes(conv.channel) && conv.channel !== "note" && (
                <option value={conv.channel}>{CHANNEL_LABEL[conv.channel] || conv.channel}</option>
              )}
            </select>
            {!channelConnected && (
              <span style={{ fontSize: 10.5, color: "var(--ip-warning, #b45309)" }}>
                {cap?.capabilities?.length ? "not connected" : "check integration"}
              </span>
            )}
          </div>
        )}
        {mode === "message" && channel === conv.channel && (
          <button type="button" onClick={sendAiDraft} disabled={aiDrafting}
            style={{ fontSize: 11, padding: "3px 10px", borderRadius: 6, border: "1px solid var(--ip-line)", background: "var(--ip-primary-soft)", color: "var(--ip-primary)", cursor: aiDrafting ? "wait" : "pointer", fontWeight: 700 }}>
            {aiDrafting ? "Drafting…" : "✨ AI draft"}
          </button>
        )}
      </div>

      {notice && (
        <div style={{ fontSize: 12, color: "var(--ip-muted)", marginBottom: 8 }}>{notice}</div>
      )}

      {mode === "voice" ? (
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
          <input value={voiceNumber} onChange={e => setVoiceNumber(e.target.value)}
            placeholder={conv.lead_phone || "+1 555 000 0000"}
            style={{ flex: 1, minWidth: 180, padding: "9px 12px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", fontSize: 13 }} />
          <input value={voiceFrom} onChange={e => setVoiceFrom(e.target.value)}
            placeholder="Caller ID (optional)"
            style={{ width: 160, padding: "9px 12px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", fontSize: 13 }} />
          <button type="submit" disabled={sending}
            style={{ padding: "9px 18px", borderRadius: 8, border: "none", background: "var(--ip-ink)", color: "#fff", fontSize: 13, fontWeight: 700, cursor: sending ? "wait" : "pointer" }}>
            {sending ? "Dialing…" : "Call"}
          </button>
          <span style={{ fontSize: 11, color: "var(--ip-muted)" }}>
            Rings your softphone, then connects to the number. Policy-checked.
          </span>
        </div>
      ) : (
        <>
          {/* Channel-specific fields */}
          {mode === "message" && channel === "email" && (
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8, marginBottom: 8 }}>
              <input value={subject} onChange={e => setSubject(e.target.value)}
                placeholder={`Subject${conv.subject ? ` — Re: ${conv.subject}` : ""}`}
                style={{ gridColumn: "1 / -1", padding: "8px 12px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", fontSize: 13 }} />
              <input value={cc} onChange={e => setCc(e.target.value)} placeholder="CC (comma-separated)"
                style={{ padding: "8px 12px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", fontSize: 12 }} />
              <input value={bcc} onChange={e => setBcc(e.target.value)} placeholder="BCC (comma-separated)"
                style={{ padding: "8px 12px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", fontSize: 12 }} />
            </div>
          )}

          {mode === "message" && channel === "whatsapp" && (
            <div style={{ marginBottom: 8, fontSize: 11.5 }}>
              {!windowOpen && (
                <div style={{ color: "var(--ip-warning, #b45309)", marginBottom: 6 }}>
                  ⚠ 24-hour reply window closed — an approved template is required.
                </div>
              )}
              {(useTemplate || !windowOpen) && (
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center", marginBottom: 6 }}>
                  <input value={templateName} onChange={e => setTemplateName(e.target.value)}
                    placeholder="Template name (e.g. follow_up_v1)"
                    style={{ flex: 1, minWidth: 160, padding: "7px 10px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", fontSize: 12 }} />
                  <input value={templateLang} onChange={e => setTemplateLang(e.target.value)}
                    placeholder="en" style={{ width: 64, padding: "7px 10px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", fontSize: 12 }} />
                  <input value={templateParams} onChange={e => setTemplateParams(e.target.value)}
                    placeholder="Params (comma-separated)"
                    style={{ flex: 1, minWidth: 160, padding: "7px 10px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", fontSize: 12 }} />
                </div>
              )}
              {windowOpen && (
                <label style={{ display: "inline-flex", alignItems: "center", gap: 5, color: "var(--ip-muted)", cursor: "pointer" }}>
                  <input type="checkbox" checked={useTemplate} onChange={e => setUseTemplate(e.target.checked)} />
                  Send as template
                </label>
              )}
            </div>
          )}

          <textarea
            value={body}
            onChange={e => setBody(e.target.value)}
            onKeyDown={onKeyDown}
            rows={mode === "note" ? 3 : 3}
            placeholder={
              mode === "note"
                ? "Internal note — visible to your team only, never sent to the customer…"
                : channel === "email" ? "Write your reply… (Ctrl+Enter to send)"
                : channel === "sms" ? "SMS text…"
                : channel === "whatsapp" && useTemplate ? "Template body fallback…"
                : `Reply via ${CHANNEL_LABEL[channel] || channel}… (Ctrl+Enter to send)`
            }
            style={{
              width: "100%", padding: "10px 14px", borderRadius: 8,
              border: mode === "note" ? "1px dashed #d97706" : "1px solid var(--ip-line-strong)",
              fontSize: 13, resize: "vertical", fontFamily: "inherit",
              background: mode === "note" ? "#fffbeb" : "var(--ip-paper)",
            }}
          />

          {/* Meta row */}
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8, marginTop: 8 }}>
            <div style={{ display: "flex", gap: 10, alignItems: "center", fontSize: 11, color: "var(--ip-muted)", flexWrap: "wrap" }}>
              {mode === "message" && channel === "sms" && (
                <span>{sms.length}/{sms.limit} chars · {sms.encoding} · {sms.segments} segment{sms.segments === 1 ? "" : "s"}</span>
              )}
              {mode === "message" && channel === "email" && (
                <>
                  <label style={{ cursor: "pointer", fontWeight: 600 }}>
                    📎 Attach
                    <input ref={fileRef} type="file" multiple style={{ display: "none" }}
                      onChange={e => {
                        const files = Array.from(e.target.files || []);
                        files.forEach(f => void uploadFile(f));
                        e.target.value = "";
                      }} />
                  </label>
                  {uploading && <span>Uploading…</span>}
                  {attachments.map(a => (
                    <span key={a.id} style={{ background: "var(--ip-surface-2)", borderRadius: 6, padding: "2px 8px", display: "inline-flex", gap: 4, alignItems: "center" }}>
                      {a.name}
                      <button type="button" onClick={() => setAttachments(p => p.filter(x => x.id !== a.id))}
                        style={{ border: "none", background: "none", cursor: "pointer", color: "var(--ip-muted)" }}>×</button>
                    </span>
                  ))}
                </>
              )}
              {mode === "note" && <span>Saved to this conversation — not sent externally.</span>}
              <span style={{ opacity: 0.7 }}>Ctrl+Enter to send · drafts autosave</span>
            </div>

            <button type="submit" disabled={sending || uploading || !supported}
              style={{
                padding: "8px 20px", borderRadius: 6, border: "none",
                background: mode === "note" ? "#d97706" : channel === "whatsapp" ? "var(--ip-success)" : channel === "instagram" ? "#db2777" : "var(--ip-ink)",
                color: "#fff", fontSize: 13, fontWeight: 700,
                cursor: sending || uploading ? "wait" : "pointer",
                opacity: !supported ? 0.5 : 1,
              }}>
              {sending ? "Sending…" : uploading ? "Uploading…" : mode === "note" ? "Save note" : `Send ${CHANNEL_LABEL[channel] || channel}`}
            </button>
          </div>
        </>
      )}
    </form>
  );
}
