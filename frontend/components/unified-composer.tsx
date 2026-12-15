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
  participants?: string[];
  messages?: { direction?: string; created_at?: string; body?: string; status?: string; error?: string | null }[];
}

interface ChannelCap {
  channel: string;
  connected?: boolean;
  capabilities?: string[];
  accounts?: { sender_id?: string | null; display_name?: string | null; provider?: string | null }[];
}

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

type ReplyMode = "reply" | "reply_all" | "forward";
interface ComposerDraft {
  body: string; subject: string; cc: string; bcc: string; forwardTo: string;
  replyMode: ReplyMode; useTemplate: boolean; templateName: string;
  templateLang: string; templateParams: string; interactiveButtons: string;
  richMode: boolean;
}
function draftKey(convId: string, channel: string, mode: Mode) {
  return `ip-draft:${convId}:${channel}:${mode}`;
}
function loadDraft(key: string): Partial<ComposerDraft> | null {
  try {
    const raw = localStorage.getItem(key);
    if (!raw) return null;
    if (!raw.startsWith("{")) return { body: raw }; // legacy plain-text draft
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === "object" ? parsed : null;
  } catch { return null; }
}
function saveDraft(key: string, data: ComposerDraft) {
  try {
    const hasContent = Boolean(data.body || data.subject || data.cc || data.bcc || data.forwardTo || data.templateName || data.interactiveButtons);
    if (hasContent) localStorage.setItem(key, JSON.stringify(data));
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
  const { fetchWithAuth, token } = useAuth();
  const conv = conversation;
  const [mode, setMode] = useState<Mode>("message");
  const [channel, setChannel] = useState<string>(conv.channel);
  const [body, setBody] = useState("");
  const [subject, setSubject] = useState("");
  const [cc, setCc] = useState("");
  const [bcc, setBcc] = useState("");
  const [replyMode, setReplyMode] = useState<ReplyMode>("reply");
  const [forwardTo, setForwardTo] = useState("");
  const [richMode, setRichMode] = useState(false);
  const [interactiveButtons, setInteractiveButtons] = useState("");
  const [templateName, setTemplateName] = useState("");
  const [templateLang, setTemplateLang] = useState("en");
  const [templateParams, setTemplateParams] = useState("");
  const [useTemplate, setUseTemplate] = useState(false);
  const [attachments, setAttachments] = useState<{ id: string; name: string }[]>([]);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const [sending, setSending] = useState(false);
  const [sendFailed, setSendFailed] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [aiDrafting, setAiDrafting] = useState(false);
  const [voiceNumber, setVoiceNumber] = useState("");
  const [voiceFrom, setVoiceFrom] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const sendingRef = useRef(false);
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
    const draft = loadDraft(key);
    setBody(draft?.body || "");
    setSubject(draft?.subject || ""); setCc(draft?.cc || ""); setBcc(draft?.bcc || "");
    setForwardTo(draft?.forwardTo || ""); setReplyMode(draft?.replyMode || "reply");
    setRichMode(Boolean(draft?.richMode)); setInteractiveButtons(draft?.interactiveButtons || "");
    setTemplateName(draft?.templateName || ""); setTemplateLang(draft?.templateLang || "en");
    setTemplateParams(draft?.templateParams || ""); setUseTemplate(Boolean(draft?.useTemplate));
    setAttachments([]); setNotice(null); setSendFailed(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [conv.id, channel, mode]);
  useEffect(() => {
    const t = setTimeout(() => saveDraft(key, {
      body: bodyRef.current, subject, cc, bcc, forwardTo, replyMode,
      useTemplate, templateName, templateLang, templateParams,
      interactiveButtons, richMode,
    }), 400);
    return () => clearTimeout(t);
  }, [key, body, subject, cc, bcc, forwardTo, replyMode, useTemplate,
      templateName, templateLang, templateParams, interactiveButtons, richMode]);

  // External injections (draft shortcuts) overwrite the body once per nonce.
  const lastNonce = useRef(0);
  useEffect(() => {
    if (injectText && injectText.nonce !== lastNonce.current) {
      lastNonce.current = injectText.nonce;
      setBody(injectText.text);
    }
  }, [injectText]);

  const resetDraft = () => {
    setBody(""); setSubject(""); setCc(""); setBcc(""); setForwardTo("");
    setTemplateName(""); setTemplateParams(""); setInteractiveButtons("");
    setUseTemplate(false); setReplyMode("reply"); setRichMode(false);
    try { localStorage.removeItem(keyRef.current); } catch { /* ignore */ }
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
    setUploadProgress(0);
    try {
      const att = await new Promise<any>((resolve, reject) => {
        const xhr = new XMLHttpRequest();
        xhr.open("POST", `${API_BASE}/attachments/upload`);
        xhr.withCredentials = true;
        if (token) xhr.setRequestHeader("Authorization", `Bearer ${token}`);
        xhr.upload.onprogress = (ev) => {
          if (ev.lengthComputable) setUploadProgress(Math.round((ev.loaded / ev.total) * 100));
        };
        xhr.onload = () => {
          let data: any = {};
          try { data = JSON.parse(xhr.responseText || "{}"); } catch { /* ignore */ }
          if (xhr.status >= 200 && xhr.status < 300) resolve(data);
          else reject(new Error(data.detail || "Upload failed"));
        };
        xhr.onerror = () => reject(new Error("Upload failed"));
        const fd = new FormData();
        fd.append("file", file);
        xhr.send(fd);
      });
      setAttachments(prev => [...prev, { id: att.id, name: att.filename_safe }]);
    } catch (e: any) {
      setNotice(e.message || "Attachment upload failed.");
      setTimeout(() => setNotice(null), 4000);
    } finally {
      setUploading(false);
      setUploadProgress(null);
    }
  };

  const handleSend = async (e?: React.FormEvent) => {
    e?.preventDefault();
    if (sendingRef.current || uploading) return;
    if (mode === "voice") { await handleVoiceCall(); return; }
    if (!body.trim()) {
      setNotice("Write a message before sending.");
      return;
    }
    if (channel === "whatsapp" && !windowOpen && !useTemplate) {
      setNotice("WhatsApp's 24-hour window has closed — send an approved template instead.");
      setTimeout(() => setNotice(null), 5000);
      return;
    }
    if (mode === "message" && channel !== "email" && channel !== "web_chat" && !capsFor(channel)?.connected) {
      setNotice(`No connected ${CHANNEL_LABEL[channel] || channel} account for this workspace. Connect it in Settings → Integrations.`);
      setTimeout(() => setNotice(null), 5000);
      return;
    }
    if (mode === "message" && channel === "email" && replyMode === "forward" && !forwardTo.trim()) {
      setNotice("Enter at least one recipient in Forward to.");
      return;
    }
    if (mode === "message" && channel === "whatsapp" && !useTemplate) {
      const btns = interactiveButtons.split(",").map(s => s.trim()).filter(Boolean);
      if (btns.length > 3) {
        setNotice("WhatsApp quick replies support at most 3 buttons.");
        return;
      }
      if (btns.some(b => b.length > 20)) {
        setNotice("Each WhatsApp button title must be 20 characters or fewer.");
        return;
      }
    }
    sendingRef.current = true;
    setSending(true);
    setSendFailed(false);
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
          payload.reply_mode = replyMode;
          payload.body_format = richMode ? "rich" : "text";
          const ccList = cc.split(",").map(s => s.trim()).filter(Boolean);
          const bccList = bcc.split(",").map(s => s.trim()).filter(Boolean);
          if (replyMode === "forward") {
            const fwd = forwardTo.split(",").map(s => s.trim()).filter(Boolean);
            if (fwd.length) payload.forward_to = fwd;
          } else if (ccList.length) {
            payload.cc = ccList;
          }
          if (bccList.length) payload.bcc = bccList;
          if (attachments.length) payload.attachment_ids = attachments.map(a => a.id);
        } else if (channel === "whatsapp") {
          if (useTemplate) {
            payload.template_name = templateName.trim();
            payload.template_language = templateLang;
            const params = templateParams.split(",").map(s => s.trim()).filter(Boolean);
            if (params.length) {
              payload.template_components = [{
                type: "body",
                parameters: params.map(p => ({ type: "text", text: p })),
              }];
            }
          } else {
            const btns = interactiveButtons.split(",").map(s => s.trim()).filter(Boolean);
            if (btns.length) payload.interactive_buttons = btns;
            if (attachments.length) payload.attachment_ids = [attachments[0].id];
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
      setSendFailed(true);
      setNotice(err.message || "Could not send. Your draft is preserved.");
    } finally {
      sendingRef.current = false;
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

  const applyFormat = (kind: "bold" | "italic" | "bullet" | "link") => {
    const ta = textareaRef.current;
    const start = ta?.selectionStart ?? body.length;
    const end = ta?.selectionEnd ?? body.length;
    const selected = body.slice(start, end) || (kind === "link" ? "link text" : "text");
    let inserted = selected;
    if (kind === "bold") inserted = `**${selected}**`;
    else if (kind === "italic") inserted = `*${selected}*`;
    else if (kind === "bullet") inserted = `\n- ${selected}`;
    else inserted = `[${selected}](https://)`;
    const next = body.slice(0, start) + inserted + body.slice(end);
    setBody(next);
    setRichMode(true);
    setTimeout(() => {
      if (!textareaRef.current) return;
      textareaRef.current.focus();
      const caret = start + inserted.length;
      textareaRef.current.setSelectionRange(caret, caret);
    }, 0);
  };

  const startReplyAll = () => {
    setReplyMode("reply_all");
    const others = (conv.participants || [])
      .map(e => e.trim())
      .filter(e => e && e.toLowerCase() !== (conv.lead_email || "").toLowerCase());
    if (!cc.trim() && others.length) setCc(Array.from(new Set(others)).join(", "));
  };

  const sms = smsStats(body);
  const cap = capsFor(channel);
  const channelCapsList = cap?.capabilities || [];
  const channelConnected = channel === "email" || channel === "web_chat"
    ? true : !!cap?.connected;
  const supported = mode === "note" || mode === "voice" || REPLY_CHANNELS.includes(channel);
  const senderAccount = cap?.accounts?.[0];
  const waTemplateAllowed = channel === "whatsapp" && channelCapsList.includes("templates");
  const waInteractiveAllowed = channel === "whatsapp" && channelCapsList.includes("interactive_buttons");
  const waMediaAllowed = channel === "whatsapp" && channelCapsList.includes("media");
  const emailAttachAllowed = mode === "message" && (channel === "email" || waMediaAllowed);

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
            {mode === "message" && channelConnected && (
              <span style={{ fontSize: 10.5, color: "var(--ip-muted)" }}>
                From: {channel === "email"
                  ? "connected mailbox"
                  : senderAccount?.display_name || senderAccount?.sender_id || `connected ${CHANNEL_LABEL[channel] || channel} account`}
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

      {mode === "message" && !channelConnected && channel !== "email" && channel !== "web_chat" && (
        <div role="alert" style={{ fontSize: 11.5, color: "#b45309", background: "#fffbeb", border: "1px solid #fde68a", borderRadius: 8, padding: "6px 10px", marginBottom: 8 }}>
          No connected {CHANNEL_LABEL[channel] || channel} account is available for this workspace. Connect it in Settings → Integrations before sending.
        </div>
      )}
      {notice && (
        <div role="status" style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12, color: "var(--ip-muted)", marginBottom: 8 }}>
          <span>{notice}</span>
          {sendFailed && (
            <button type="button" onClick={() => void handleSend()} disabled={sending || uploading}
              style={{ fontSize: 11, padding: "2px 8px", borderRadius: 6, border: "1px solid var(--ip-line)", background: "var(--ip-paper)", cursor: "pointer", fontWeight: 700 }}>
              Retry send
            </button>
          )}
        </div>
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
            <div style={{ display: "flex", flexDirection: "column", gap: 8, marginBottom: 8 }}>
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
                {([["reply", "Reply"], ["reply_all", "Reply all"], ["forward", "Forward"]] as [ReplyMode, string][]).map(([rm, label]) => (
                  <button key={rm} type="button" onClick={() => rm === "reply_all" ? startReplyAll() : setReplyMode(rm)}
                    aria-pressed={replyMode === rm}
                    style={{ padding: "4px 10px", borderRadius: 6, fontSize: 11.5, fontWeight: 700, cursor: "pointer",
                      border: replyMode === rm ? "1px solid var(--ip-primary)" : "1px solid var(--ip-line)",
                      background: replyMode === rm ? "var(--ip-primary-soft)" : "transparent",
                      color: replyMode === rm ? "var(--ip-primary)" : "var(--ip-muted)" }}>
                    {label}
                  </button>
                ))}
                <span style={{ fontSize: 11, color: "var(--ip-muted)" }}>
                  To: {conv.lead_email || conv.lead_name || "customer"}
                </span>
              </div>
              {replyMode === "forward" && (
                <input value={forwardTo} onChange={e => setForwardTo(e.target.value)} aria-label="Forward to email addresses"
                  placeholder="Forward to (comma-separated email addresses)"
                  style={{ padding: "8px 12px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", fontSize: 12 }} />
              )}
              <input value={subject} onChange={e => setSubject(e.target.value)} aria-label="Email subject"
                placeholder={`Subject${conv.subject ? ` — Re: ${conv.subject}` : ""}`}
                style={{ padding: "8px 12px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", fontSize: 13 }} />
              {replyMode !== "forward" && (
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                  <input value={cc} onChange={e => setCc(e.target.value)} aria-label="CC recipients" placeholder="CC (comma-separated)"
                    style={{ padding: "8px 12px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", fontSize: 12 }} />
                  <input value={bcc} onChange={e => setBcc(e.target.value)} aria-label="BCC recipients" placeholder="BCC (comma-separated)"
                    style={{ padding: "8px 12px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", fontSize: 12 }} />
                </div>
              )}
              <div style={{ display: "flex", gap: 6, alignItems: "center", flexWrap: "wrap" }}>
                <span style={{ fontSize: 10.5, fontWeight: 700, color: "var(--ip-muted)" }}>FORMAT:</span>
                {([["bold", "B"], ["italic", "I"], ["bullet", "• List"], ["link", "Link"]] as ["bold" | "italic" | "bullet" | "link", string][]).map(([kind, label]) => (
                  <button key={kind} type="button" onClick={() => applyFormat(kind)} aria-label={`Insert ${kind}`}
                    style={{ padding: "3px 8px", borderRadius: 6, border: "1px solid var(--ip-line)", background: "var(--ip-paper)", fontSize: 11, fontWeight: kind === "bold" ? 800 : 600, fontStyle: kind === "italic" ? "italic" : "normal", cursor: "pointer" }}>
                    {label}
                  </button>
                ))}
                <span style={{ fontSize: 10.5, color: "var(--ip-muted)" }}>Rich email is sent as HTML; replies keep In-Reply-To / References headers.</span>
              </div>
            </div>
          )}

          {mode === "message" && channel === "whatsapp" && (
            <div style={{ marginBottom: 8, fontSize: 11.5 }}>
              {!windowOpen && (
                <div style={{ color: "var(--ip-warning, #b45309)", marginBottom: 6 }}>
                  ⚠ 24-hour reply window closed — an approved template is required.
                </div>
              )}
              {cap?.connected && waTemplateAllowed && (
                <>
                  {(useTemplate || !windowOpen) && (
                    <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center", marginBottom: 6 }}>
                      <input value={templateName} onChange={e => setTemplateName(e.target.value)} aria-label="WhatsApp template name"
                        placeholder="Template name (e.g. follow_up_v1)"
                        style={{ flex: 1, minWidth: 160, padding: "7px 10px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", fontSize: 12 }} />
                      <input value={templateLang} onChange={e => setTemplateLang(e.target.value)} aria-label="Template language"
                        placeholder="en" style={{ width: 64, padding: "7px 10px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", fontSize: 12 }} />
                      <input value={templateParams} onChange={e => setTemplateParams(e.target.value)} aria-label="Template parameters"
                        placeholder="Params (comma-separated)"
                        style={{ flex: 1, minWidth: 160, padding: "7px 10px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", fontSize: 12 }} />
                    </div>
                  )}
                  {windowOpen && (
                    <label style={{ display: "inline-flex", alignItems: "center", gap: 5, color: "var(--ip-muted)", cursor: "pointer" }}>
                      <input type="checkbox" checked={useTemplate} onChange={e => setUseTemplate(e.target.checked)} />
                      Send as approved template
                    </label>
                  )}
                </>
              )}
              {!windowOpen && !waTemplateAllowed && (
                <div style={{ color: "var(--ip-warning, #b45309)", fontWeight: 700 }}>
                  Templates are unavailable until a WhatsApp account is connected.
                </div>
              )}
              {windowOpen && !useTemplate && cap?.connected && waInteractiveAllowed && (
                <div style={{ marginTop: 6 }}>
                  <input value={interactiveButtons} onChange={e => setInteractiveButtons(e.target.value)}
                    aria-label="WhatsApp quick reply buttons"
                    placeholder="Quick reply buttons (comma-separated, up to 3, max 20 chars each)"
                    style={{ width: "100%", padding: "7px 10px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", fontSize: 12 }} />
                </div>
              )}
              {channelCapsList.length > 0 && (!cap?.connected || !waMediaAllowed) && (
                <div style={{ marginTop: 6, color: "var(--ip-muted)", fontSize: 10.5 }}>
                  Attachments and interactive controls appear only for connected WhatsApp accounts that support them.
                </div>
              )}
            </div>
          )}

          <textarea
            ref={textareaRef}
            aria-label={mode === "note" ? "Internal note" : `${CHANNEL_LABEL[channel] || channel} message body`}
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
              {emailAttachAllowed && (
                <>
                  <label style={{ cursor: waMediaAllowed && attachments.length >= 1 ? "not-allowed" : "pointer", fontWeight: 600 }}>
                    📎 Attach
                    <input ref={fileRef} type="file" multiple={!waMediaAllowed}
                      disabled={waMediaAllowed && attachments.length >= 1}
                      accept={waMediaAllowed ? ".png,.jpg,.jpeg,.pdf,.doc,.docx,.xls,.xlsx" : undefined}
                      style={{ display: "none" }}
                      onChange={e => {
                        const files = Array.from(e.target.files || []);
                        files.forEach(f => void uploadFile(f));
                        e.target.value = "";
                      }} />
                  </label>
                  {uploading && <span>Uploading… {uploadProgress != null ? `${uploadProgress}%` : ""}</span>}
                  {attachments.map(a => (
                    <span key={a.id} style={{ background: "var(--ip-surface-2)", borderRadius: 6, padding: "2px 8px", display: "inline-flex", gap: 4, alignItems: "center" }}>
                      {a.name}
                      <button type="button" aria-label={`Remove attachment ${a.name}`} onClick={() => setAttachments(p => p.filter(x => x.id !== a.id))}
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
