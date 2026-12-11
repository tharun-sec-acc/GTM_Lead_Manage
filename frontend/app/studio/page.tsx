"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import UiIcon from "../../components/ui-icon";
import AICoBuilderModal from "../../components/ai-co-builder";
import { getApiBase } from "../../lib/api-config";
import { useAuth } from "../../lib/auth-context";
import workspace from "./workspace.module.css";

interface WhatsAppButton {
 type: "QUICK_REPLY" | "URL" | "PHONE_NUMBER";
 text: string;
 url?: string;
 phone_number?: string;
}

interface WhatsAppTemplate {
 id: string;
 name: string;
 category: "MARKETING" | "UTILITY" | "AUTHENTICATION";
 language: string;
 header_type: "NONE" | "TEXT" | "IMAGE" | "DOCUMENT" | "VIDEO";
 header_content?: string | null;
 body_text: string;
 footer_text?: string | null;
 buttons: WhatsAppButton[];
 meta_status: string;
 meta_template_id?: string | null;
 quality_rating: string;
 created_at: string;
}

interface EmailBlock {
 id: string;
 type: "header" | "hero" | "text" | "columns" | "button" | "quote" | "signature" | "footer";
 content: Record<string, any>;
}

interface CustomEmailTemplate {
 id: string;
 name: string;
 subject: string;
 preheader?: string | null;
 category: string;
 blocks: EmailBlock[];
 html_content?: string | null;
 is_active: boolean;
}

interface BotNode {
 id: string;
 type: "trigger" | "message" | "question" | "condition" | "switch" | "ai_agent" | "handoff" | "booking" | "webhook";
 title: string;
 data: Record<string, any>;
 next_node_id?: string | null;
}

interface PulseBotFlow {
 id: string;
 name: string;
 trigger_keyword: string;
 trigger_type: string;
 description?: string | null;
 nodes: BotNode[];
 is_active: boolean;
 total_conversations: number;
 resolved_by_bot: number;
 transferred_to_human: number;
}

interface ChatMessage {
 sender: "user" | "bot";
 text: string;
 buttons?: { title: string; payload: string }[];
 time: string;
}

function NodeSettings({ node, nodes, update }: { node: BotNode; nodes: BotNode[]; update: (node: BotNode) => void }) {
 const setField = (key: string, value: unknown) => update({ ...node, data: { ...node.data, [key]: value } });
 const options = nodes.map(item => <option key={item.id} value={item.id}>{item.title}</option>);
 const branches: { operator?: string; value?: string; next_node_id?: string }[] = node.data.branches || [];
 const branching = node.type === "condition" || node.type === "switch";
 const changeBranch = (index: number, edit: Partial<(typeof branches)[number]>) =>
   setField("branches", branches.map((branch, position) => position === index ? { ...branch, ...edit } : branch));

 return (
   <details style={{ marginTop: 10 }}>
     <summary>Edit step</summary>
     <label>Step name<input value={node.title} onChange={event => update({ ...node, title: event.target.value })} /></label>
     {["message", "handoff", "question", "booking"].includes(node.type) && (() => {
       const key = node.type === "question" ? "question" : node.type === "booking" ? "calendar_link" : "message";
       const label = node.type === "question" ? "Prompt" : node.type === "booking" ? "Booking link" : "Reply text";
       return <label>{label}<textarea rows={2} value={node.data[key] || ""} onChange={event => setField(key, event.target.value)} /></label>;
     })()}
     {node.type === "question" && (
       <>
         <label>Answer format
           <select value={node.data.input_type || "text"} onChange={event => setField("input_type", event.target.value)}>
             <option value="text">Text</option><option value="email">Email address</option><option value="phone">International phone</option>
             <option value="date">Date</option><option value="choice">One of the listed options</option>
           </select>
         </label>
         <label>Save answer as<input value={node.data.save_to_field || ""} onChange={event => setField("save_to_field", event.target.value)} /></label>
         <label>Reply options, separated by commas<input value={(node.data.options || []).join(",")} onChange={event => setField("options", event.target.value.split(","))} /></label>
       </>
     )}
     {branching && (
       <>
         <label>Variable to check<input placeholder="Customer message if blank" value={node.data.field || ""} onChange={event => setField("field", event.target.value)} /></label>
         {branches.map((branch, index) => (
           <fieldset key={index} style={{ border: "1px solid var(--ip-line-strong)", margin: "12px 0", borderRadius: 8 }}>
             <legend>Branch {index + 1}</legend>
             <label>Match
               <select value={branch.operator || "contains"} onChange={event => changeBranch(index, { operator: event.target.value })}>
                 <option value="contains">Contains</option><option value="equals">Equals</option>
                 <option value="is_set">Has a value</option><option value="is_empty">Is empty</option>
               </select>
             </label>
             {!["is_set", "is_empty"].includes(branch.operator || "") && (
               <label>Compare with<input value={branch.value || ""} onChange={event => changeBranch(index, { value: event.target.value })} /></label>
             )}
             <label>Go to
               <select value={branch.next_node_id || ""} onChange={event => changeBranch(index, { next_node_id: event.target.value })}>
                 <option value="">Select a step</option>{options}
               </select>
             </label>
             <button type="button" className="secondary" onClick={() => setField("branches", branches.filter((_, position) => position !== index))}>Remove branch</button>
           </fieldset>
         ))}
         <button type="button" className="secondary" onClick={() => setField("branches", [...branches, { operator: "equals", value: "", next_node_id: "" }])}>Add branch</button>
       </>
     )}
     {node.type !== "handoff" && (
       <label>{branching ? "Otherwise go to" : "Next step"}
         <select value={(branching ? node.data.default_node_id : undefined) || node.next_node_id || ""} onChange={event => {
           const target = event.target.value || null;
           update({ ...node, next_node_id: target, data: branching ? { ...node.data, default_node_id: target } : node.data });
         }}>
           <option value="">End flow</option>{options}
         </select>
       </label>
     )}
   </details>
 );
}

function InboxReplyDraft({ botId }: { botId: string }) {
 const { fetchWithAuth, organization } = useAuth();
 const [conversations, setConversations] = useState<{ id: string; lead_id: string | null; lead_name: string | null; subject: string | null }[]>([]);
 const [conversationId, setConversationId] = useState("");
 const [message, setMessage] = useState("");
 const [feedback, setFeedback] = useState("");
 const [submittedId, setSubmittedId] = useState("");
 const [saving, setSaving] = useState(false);

 useEffect(() => {
   const controller = new AbortController();
   setFeedback("Looking up WhatsApp conversations…");
   void fetchWithAuth("/api/inbox?channel=whatsapp&status=open&limit=100", { signal: controller.signal })
     .then(async response => {
       if (!response.ok) throw new Error();
       const items = (await response.json()) as typeof conversations;
       if (controller.signal.aborted) return;
       const linkedItems = items.filter(item => item.lead_id);
       setConversations(linkedItems);
       setFeedback(linkedItems.length ? "" : "There are no open WhatsApp conversations linked to accounts.");
     })
     .catch(() => { if (!controller.signal.aborted) setFeedback("Could not load WhatsApp conversations."); });
   return () => controller.abort();
 }, [organization?.id]);

 async function addDraft(event: React.FormEvent<HTMLFormElement>) {
   event.preventDefault();
   if (!message.trim() || !conversationId) return;
   setFeedback("");
   setSubmittedId("");
   setSaving(true);
   try {
     const response = await fetchWithAuth(
       `/api/studio/bots/${botId}/prepare-reply?conversation_id=${encodeURIComponent(conversationId)}`,
       { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ message: message.trim() }) },
     );
     const data = await response.json().catch(() => ({}));
     if (!response.ok) {
       setFeedback(typeof data.detail === "string" ? data.detail : "Could not save the draft.");
     } else if (data.note_id) {
       setFeedback("Draft saved as an internal note.");
       setSubmittedId(conversationId);
       setMessage("");
     } else {
       setFeedback("This bot did not produce a reply to save.");
     }
   } catch {
     setFeedback("Could not save the draft.");
   } finally {
     setSaving(false);
   }
 }

 return (
   <form onSubmit={addDraft} style={{ marginTop: 20, background: "var(--ip-paper)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: 14 }}>
     <h3 style={{ margin: "0 0 6px", fontSize: 15 }}>Prepare an inbox reply</h3>
     <p style={{ margin: 0, fontSize: 13, color: "var(--ip-muted)" }}>Save the bot’s draft as an internal note for your team to review.</p>
     <label>WhatsApp conversation
       <select required value={conversationId} onChange={event => setConversationId(event.target.value)}>
         <option value="">Choose a conversation</option>
         {conversations.map(item => <option key={item.id} value={item.id}>{item.lead_name || "Account"}{item.subject ? ` · ${item.subject}` : ""}</option>)}
       </select>
     </label>
     <label>Customer message<textarea required maxLength={4000} rows={2} value={message} onChange={event => setMessage(event.target.value)} /></label>
     <button type="submit" disabled={saving || !conversationId || !message.trim()}>{saving ? "Saving…" : "Save to inbox"}</button>
     {feedback && <p role="status" style={{ marginBottom: 0 }}>{feedback}</p>}
     {submittedId && <Link href={`/omnichannel?conversation=${encodeURIComponent(submittedId)}`}>Open the conversation</Link>}
   </form>
 );
}

function StudioContent() {
 const { fetchWithAuth, organization, user } = useAuth();
 const canManageMeta = Boolean(user?.is_superadmin || ["owner", "admin", "manager"].includes(organization?.role || ""));
 const canPrepareReply = canManageMeta || organization?.role === "rep";
 const [activeTab, setActiveTab] = useState<"whatsapp" | "email" | "bots" | "broadcast">("whatsapp");

  // Data States
 const [waTemplates, setWaTemplates] = useState<WhatsAppTemplate[]>([]);
 const [emailTemplates, setEmailTemplates] = useState<CustomEmailTemplate[]>([]);
 const [bots, setBots] = useState<PulseBotFlow[]>([]);
 const [loading, setLoading] = useState<boolean>(true);
 const [notice, setNotice] = useState<string | null>(null);
 const [saving, setSaving] = useState<boolean>(false);

  // Selected for editing
 const [selectedWa, setSelectedWa] = useState<WhatsAppTemplate | null>(null);
 const [bodyExamples, setBodyExamples] = useState<Record<number, string>>({});
 const [headerExample, setHeaderExample] = useState("");
 const [metaBusy, setMetaBusy] = useState(false);
 const [metaNotice, setMetaNotice] = useState("");
 const waLinked = Boolean(selectedWa?.meta_template_id);
 const waSaved = Boolean(selectedWa && !selectedWa.id.startsWith("draft_") &&
   JSON.stringify(selectedWa) === JSON.stringify(waTemplates.find(item => item.id === selectedWa.id)));
 const bodyPlaceholderNumbers = Array.from(new Set(
   Array.from((selectedWa?.body_text || "").matchAll(/\{\{([1-9][0-9]?)\}\}/g), match => Number(match[1]))
 )).sort((a, b) => a - b);
 useEffect(() => {
   setBodyExamples({});
   setHeaderExample("");
   setMetaNotice("");
 }, [selectedWa?.id, organization?.id]);
 const [selectedEmail, setSelectedEmail] = useState<CustomEmailTemplate | null>(null);
 const [emailChecks, setEmailChecks] = useState<{ warnings: string[]; variables_detected: string[]; open_tracking_note: string } | null>(null);
 const [checkingEmail, setCheckingEmail] = useState(false);
 useEffect(() => setEmailChecks(null), [selectedEmail]);
 const [selectedBot, setSelectedBot] = useState<PulseBotFlow | null>(null);

  // Email Preview Device Mode
 const [emailDevice, setEmailDevice] = useState<"desktop" | "mobile">("desktop");
 const [showHtmlCode, setShowHtmlCode] = useState<boolean>(false);

  // Interactive Bot Chat Simulator State
 const [chatMessages, setChatMessages] = useState<ChatMessage[]>([]);
 const [userInput, setUserInput] = useState<string>("");
 const [botSessionState, setBotSessionState] = useState<Record<string, any>>({});
 const [trace, setTrace] = useState<{ node_id: string; title: string; outcome: string; next_node_id?: string | null }[]>([]);
 const [previewOutcome, setPreviewOutcome] = useState("");
 const [singleStep, setSingleStep] = useState(false);
 const [quickReplies, setQuickReplies] = useState<string[]>([]);
 const [isSimulating, setIsSimulating] = useState<boolean>(false);

  // Node addition modal for Bot Builder
 const [showAddNodeModal, setShowAddNodeModal] = useState<boolean>(false);
 const [newNodeType, setNewNodeType] = useState<string>("message");
 const [newNodeTitle, setNewNodeTitle] = useState<string>("");
 const [newNodeContent, setNewNodeContent] = useState<string>("");

  // New Bot creation modal
 const [showCreateBotModal, setShowCreateBotModal] = useState<boolean>(false);
 const [newBotName, setNewBotName] = useState<string>("");
 const [newBotKeyword, setNewBotKeyword] = useState<string>("");
 const [newBotDesc, setNewBotDesc] = useState<string>("");

  // AI Co-Pilot Modal
 const [showAiModal, setShowAiModal] = useState<boolean>(false);

 const API_BASE = getApiBase();

 const loadAllData = async () => {
 setLoading(true);
 try {
 const [waRes, emailRes, botRes] = await Promise.all([
 fetchWithAuth("/api/studio/whatsapp-templates"),
 fetchWithAuth("/api/studio/email-templates"),
 fetchWithAuth("/api/studio/bots"),
 ]);

 if (waRes.ok) {
 const data = await waRes.json();
 setWaTemplates(data);
 if (data.length > 0 && !selectedWa) setSelectedWa(data[0]);
 }
 if (emailRes.ok) {
 const data = await emailRes.json();
 setEmailTemplates(data);
 if (data.length > 0 && !selectedEmail) setSelectedEmail(data[0]);
 }
 if (botRes.ok) {
 const data = await botRes.json();
 setBots(data);
 if (data.length > 0 && !selectedBot) {
 setSelectedBot(data[0]);
 initBotChat(data[0]);
 }
 }
 } catch {
 setNotice("Failed to load studio assets.");
 } finally {
 setLoading(false);
 }
 };

 useEffect(() => {
 loadAllData();
 }, []);

 const initBotChat = (bot: PulseBotFlow) => {
 setChatMessages([
 {
 sender: "bot",
 text: `Previewing ${bot.name}.\nType "${bot.trigger_keyword}" or tap a quick reply below to test the conversation!`,
 time: "Just now",
 },
 ]);
 setQuickReplies([bot.trigger_keyword, "TALK TO SALES", "PRICING"]);
 setBotSessionState({});
 setTrace([]);
 setPreviewOutcome("");
 };

 const handleSendSimulatedMessage = async (msgToSend?: string) => {
 const text = msgToSend ?? userInput.trim();
 if ((!text && msgToSend !== "") || !selectedBot || isSimulating) return;
 const saved = bots.find(item => item.id === selectedBot.id);
 if (!saved || JSON.stringify(saved.nodes) !== JSON.stringify(selectedBot.nodes)) {
   setNotice("Save the flow before testing these steps.");
   return;
 }

 setUserInput("");
 const newChat: ChatMessage[] = [
 ...chatMessages,
 ...(text ? [{ sender: "user" as const, text, time: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) }] : []),
 ];
 setChatMessages(newChat);
 setIsSimulating(true);

 try {
 const res = await fetchWithAuth(`/api/studio/bots/${selectedBot.id}/simulate`, {
 method: "POST",
 headers: { "Content-Type": "application/json" },
 body: JSON.stringify({
 message: text,
 session_state: botSessionState,
 single_step: singleStep,
 contact_name: "Tharun JS",
 company_name: "Apex Logistics Ltd",
 }),
 });

 if (res.ok) {
 const data = await res.json();
 const incomingMessages: ChatMessage[] = (data.replies || []).map((r: any) => ({
 sender: "bot",
 text: r.text,
 buttons: r.buttons,
 time: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
 }));

 setChatMessages([...newChat, ...incomingMessages]);
 setQuickReplies(data.quick_replies || []);
 setBotSessionState(data.next_state || {});
 setTrace(data.trace || []);
 setPreviewOutcome(data.outcome || "");
 } else {
 setNotice("Could not run the preview. Save the flow before testing.");
 }
 } catch {
 setChatMessages((prev) => [
 ...prev,
 { sender: "bot", text: " Network error executing bot flow simulation.", time: "Now" },
 ]);
 } finally {
 setIsSimulating(false);
 }
 };

 const handleSaveWaTemplate = async () => {
 if (!selectedWa) return;
 setSaving(true);
 try {
 const isDraft = selectedWa.id.startsWith("draft_");
 const url = isDraft
 ? "/api/studio/whatsapp-templates"
 : `/api/studio/whatsapp-templates/${selectedWa.id}`;
 const method = isDraft ? "POST" : "PUT";

 const res = await fetchWithAuth(url, {
 method,
 headers: { "Content-Type": "application/json" },
 body: JSON.stringify(selectedWa),
 });

 if (res.ok) {
 const saved = await res.json();
 setWaTemplates((prev) =>
 isDraft ? [saved, ...prev.filter((t) => t.id !== selectedWa.id)] : prev.map((t) => (t.id === saved.id ? saved : t))
 );
 setSelectedWa(saved);
 setNotice(`Saved ${saved.name}.`);
 setTimeout(() => setNotice(null), 5000);
 } else {
 const data = await res.json().catch(() => ({}));
 setMetaNotice(typeof data.detail === "string" ? data.detail : "Could not save this template.");
 }
 } catch {
 setNotice("Failed to save WhatsApp template.");
 } finally {
 setSaving(false);
 }
 };

 const runMetaOperation = async (template: WhatsAppTemplate, refresh: boolean) => {
   setMetaBusy(true);
   setMetaNotice("");
   try {
     const action = refresh ? "refresh-meta" : "submit-meta";
     const res = await fetchWithAuth(`/api/studio/whatsapp-templates/${template.id}/${action}`, {
       method: "POST",
       headers: { "Content-Type": "application/json" },
       body: refresh ? undefined : JSON.stringify({
         body_examples: bodyPlaceholderNumbers.map(number => bodyExamples[number] || ""),
         header_example: headerExample || null,
       }),
     });
     const data = await res.json().catch(() => ({}));
     if (!res.ok) {
       setMetaNotice(typeof data.detail === "string" ? data.detail : "Could not update the template’s Meta status.");
       return;
     }
     setWaTemplates(previous => previous.map(item => item.id === data.id ? data : item));
     setSelectedWa(previous => previous?.id === data.id ? data : previous);
     setMetaNotice(refresh ? "Review status refreshed from Meta." : "Meta received the template. See its review status below.");
   } catch {
     setMetaNotice("Could not reach the template service.");
   } finally {
     setMetaBusy(false);
   }
 };

 const checkEmail = async (template: CustomEmailTemplate) => {
   setCheckingEmail(true);
   setEmailChecks(null);
   try {
     const res = await fetchWithAuth(`/api/studio/email-templates/${template.id}/qa-check`, { method: "POST" });
     if (!res.ok) throw new Error();
     setEmailChecks(await res.json());
   } catch {
     setNotice("Could not check the saved email template.");
   } finally {
     setCheckingEmail(false);
   }
 };

 const handleSaveEmailTemplate = async () => {
 if (!selectedEmail) return;
 setSaving(true);
 try {
 const isDraft = selectedEmail.id.startsWith("draft_");
 const url = isDraft
 ? "/api/studio/email-templates"
 : `/api/studio/email-templates/${selectedEmail.id}`;
 const method = isDraft ? "POST" : "PUT";

 const res = await fetchWithAuth(url, {
 method,
 headers: { "Content-Type": "application/json" },
 body: JSON.stringify(selectedEmail),
 });

 if (res.ok) {
 const saved = await res.json();
 setEmailTemplates((prev) =>
 isDraft ? [saved, ...prev.filter((t) => t.id !== selectedEmail.id)] : prev.map((t) => (t.id === saved.id ? saved : t))
 );
 setSelectedEmail(saved);
 setNotice(`<UiIcon name="check" size={12} /> Email template [${saved.name}] saved.`);
 setTimeout(() => setNotice(null), 5000);
 }
 } catch {
 setNotice("Failed to save email template.");
 } finally {
 setSaving(false);
 }
 };

 const handleSaveBot = async () => {
 if (!selectedBot) return;
 setSaving(true);
 try {
 const isDraft = selectedBot.id.startsWith("draft_");
 const url = isDraft ? "/api/studio/bots" : `/api/studio/bots/${selectedBot.id}`;
 const method = isDraft ? "POST" : "PUT";

 const res = await fetchWithAuth(url, {
 method,
 headers: { "Content-Type": "application/json" },
 body: JSON.stringify(selectedBot),
 });

 if (res.ok) {
 const saved = await res.json();
 setBots((prev) =>
 isDraft ? [saved, ...prev.filter((b) => b.id !== selectedBot.id)] : prev.map((b) => (b.id === saved.id ? saved : b))
 );
 setSelectedBot(saved);
 setNotice(`<UiIcon name="check" size={12} /> PulseFlow bot [${saved.name}] saved.`);
 setTimeout(() => setNotice(null), 5000);
 } else {
 const error = await res.json().catch(() => ({}));
 setNotice(typeof error.detail === "string" ? error.detail : "Check the step names and connections.");
 }
 } catch {
 setNotice("Failed to save bot flow.");
 } finally {
 setSaving(false);
 }
 };

 const handleCreateNewBot = async () => {
 if (!newBotName || !newBotKeyword) return;
 const cleanKw = newBotKeyword.toUpperCase().replace(/\s+/g, "_");
 const newBotData = {
 name: newBotName,
 trigger_keyword: cleanKw,
 trigger_type: "keyword",
 description: newBotDesc || "Custom autonomous conversational bot flow",
 nodes: [
 {
 id: "node_1",
 type: "message",
 title: "Welcome Greeting",
 data: { message: `Hello {{contact_name}}! Thanks for connecting. I am your 24/7 assistant.` },
 next_node_id: "node_2",
 },
 {
 id: "node_2",
 type: "question",
 title: "Qualify Requirement",
 data: {
 question: "How can our team help your business today?",
 options: ["Request Demo", "Pricing & Quotation", "Support Ticket"],
 save_to_field: "inquiry_type",
 },
 next_node_id: "node_3",
 },
 {
 id: "node_3",
 type: "booking",
 title: "Schedule Briefing",
 data: { calendar_link: "http://localhost:3000/book/enterprise-discovery" },
 next_node_id: null,
 },
 ],
 is_active: true,
 };

 try {
 const res = await fetchWithAuth("/api/studio/bots", {
 method: "POST",
 headers: { "Content-Type": "application/json" },
 body: JSON.stringify(newBotData),
 });
 if (res.ok) {
 const created = await res.json();
 setBots([created, ...bots]);
 setSelectedBot(created);
 initBotChat(created);
 setShowCreateBotModal(false);
 setNewBotName("");
 setNewBotKeyword("");
 setNewBotDesc("");
 setNotice(` PulseFlow Bot [${created.name}] saved.`);
 setTimeout(() => setNotice(null), 5000);
 }
 } catch {
 alert("Failed to create bot.");
 }
 };

 const handleAddNodeToBot = () => {
 if (!selectedBot || !newNodeTitle) return;
 const newId = `node_${Date.now()}`;
 let dataPayload: Record<string, any> = {};

 if (newNodeType === "message") {
 dataPayload = { message: newNodeContent || "Hello! Thank you for contacting us." };
 } else if (newNodeType === "question") {
 dataPayload = {
 question: newNodeContent || "What is your primary requirement?",
 options: ["Option A", "Option B", "Option C"],
 save_to_field: "lead_preference",
 };
 } else if (newNodeType === "condition" || newNodeType === "switch") {
 dataPayload = { branches: [] };
 } else if (newNodeType === "ai_agent") {
 dataPayload = { agent_role: "Technical Solution Architect" };
 } else if (newNodeType === "booking") {
 dataPayload = { calendar_link: "http://localhost:3000/book/enterprise-discovery" };
 } else if (newNodeType === "handoff") {
 dataPayload = { message: "Escalating your inquiry to an active sales engineer..." };
 }

 const newNode: BotNode = {
 id: newId,
 type: newNodeType as any,
 title: newNodeTitle,
 data: dataPayload,
 next_node_id: null,
 };

 const lastIndex = selectedBot.nodes.length - 1;
 const updatedNodes = selectedBot.nodes.map((node, index) =>
   index === lastIndex && !node.next_node_id && node.type !== "handoff" ? { ...node, next_node_id: newId } : node,
 );
 updatedNodes.push(newNode);

 setSelectedBot({ ...selectedBot, nodes: updatedNodes });
 setShowAddNodeModal(false);
 setNewNodeTitle("");
 setNewNodeContent("");
 };

 const handleApplyAiResult = (res: any) => {
 if (!res) return;
 if (res.target_type === "whatsapp_template") {
 const newTmpl: WhatsAppTemplate = {
 id: `draft_${Date.now()}`,
 ...res.generated_content,
 meta_status: "draft",
 quality_rating: "UNKNOWN",
 created_at: new Date().toISOString(),
 };
 setWaTemplates([newTmpl, ...waTemplates]);
 setSelectedWa(newTmpl);
 setNotice(` Applied AI Generated WhatsApp Template [${newTmpl.name}]!`);
 } else if (res.target_type === "email_template") {
 const newTmpl: CustomEmailTemplate = {
 id: `draft_${Date.now()}`,
 ...res.generated_content,
 is_active: true,
 };
 setEmailTemplates([newTmpl, ...emailTemplates]);
 setSelectedEmail(newTmpl);
 setNotice(` Applied AI Generated Email Template [${newTmpl.name}]!`);
 } else if (res.target_type === "bot_flow") {
 const newBot: PulseBotFlow = {
 id: `draft_${Date.now()}`,
 ...res.generated_content,
 is_active: true,
 total_conversations: 0,
 resolved_by_bot: 0,
 transferred_to_human: 0,
 };
 setBots([newBot, ...bots]);
 setSelectedBot(newBot);
 initBotChat(newBot);
 setNotice(` Applied AI Generated PulseFlow Bot [${newBot.name}]!`);
 }
 setShowAiModal(false);
 };

 return (
    <div style={{ maxWidth: 1420, margin: "0 auto", padding: "28px 24px" }}>
 {/* 1. TOP COMMAND DECK BAR */}
      <div
 style={{
 display: "flex",
 justifyContent: "space-between",
 alignItems: "center",
 flexWrap: "wrap",
 gap: 16,
 background: "var(--ip-surface)",
 border: "1px solid var(--ip-line)",
 color: "var(--ip-ink)",
 padding: "22px 28px",
 borderRadius: 16,
 marginBottom: 24,
 }}
 >
        <div>
          <div style={{ display: "inline-flex", alignItems: "center", gap: 8, marginBottom: 6 }}>
            <span style={{ fontSize: 18 }}><UiIcon name="bolt" size={16} /></span>
            <span style={{ fontSize: 11, fontWeight: 800, color: "var(--ip-primary)", letterSpacing: "0.06em", textTransform: "uppercase" }}>
 Templates &amp; automation
            </span>
          </div>
          <h1 className="workspace-title" style={{ fontSize: 30, color: "var(--ip-ink)", margin: "2px 0 6px 0", letterSpacing: "-0.02em" }}>
 OmniFlow Studio
          </h1>
          <p style={{ color: "var(--ip-muted)", fontSize: 13.5, margin: 0, lineHeight: 1.5 }}>
 Create email and WhatsApp templates, submit WhatsApp drafts to Meta, and preview bot conversations.
          </p>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <button
 type="button"
 onClick={() => setShowAiModal(true)}
 style={{
 padding: "10px 18px",
 background: "var(--ip-primary)",
 color: "var(--ip-on-primary)",
 border: "none",
 borderRadius: 8,
 fontSize: 13.5,
 fontWeight: 700,
 cursor: "pointer",
 display: "inline-flex",
 alignItems: "center",
 gap: 8,
 boxShadow: "var(--ip-shadow-sm)",
 }}
 >
            <span><UiIcon name="spark" size={16} /></span>
            <span>Ask AI Co-Pilot to Build</span>
          </button>
        </div>
      </div>

 {notice && (
        <div
 style={{
 background: "var(--ip-success-soft)",
 border: "1px solid var(--ip-success-soft)",
 color: "var(--ip-success)",
 padding: "12px 18px",
 borderRadius: 8,
 marginBottom: 20,
 fontSize: 13.5,
 fontWeight: 600,
 display: "flex",
 justifyContent: "space-between",
 alignItems: "center",
 }}
 >
          <span>{notice}</span>
          <button onClick={() => setNotice(null)} style={{ background: "none", border: "none", color: "var(--ip-success)", cursor: "pointer", fontSize: 16 }}>✕</button>
        </div>
 )}

 {/* 2. MODE NAVIGATION TABS */}
      <div style={{ display: "flex", gap: 10, borderBottom: "2px solid var(--ip-line)", marginBottom: 26, flexWrap: "wrap" }}>
        <button
 type="button"
 onClick={() => setActiveTab("whatsapp")}
 style={{
 padding: "12px 22px",
 background: "none",
 border: "none",
 borderBottom: activeTab === "whatsapp" ? "3px solid var(--ip-primary)" : "3px solid transparent",
 color: activeTab === "whatsapp" ? "var(--ip-ink)" : "var(--ip-muted)",
 fontWeight: 700,
 fontSize: 14,
 cursor: "pointer",
 display: "flex",
 alignItems: "center",
 gap: 8,
 }}
 >
          <span><UiIcon name="chat" size={16} /></span>
          <span>Meta WhatsApp Template Studio</span>
          <span style={{ fontSize: 11, background: "var(--ip-surface-2)", padding: "2px 8px", borderRadius: 10, color: "var(--ip-muted)", fontWeight: 800 }}>
 {waTemplates.length}
          </span>
        </button>

        <button
 type="button"
 onClick={() => setActiveTab("email")}
 style={{
 padding: "12px 22px",
 background: "none",
 border: "none",
 borderBottom: activeTab === "email" ? "3px solid var(--ip-primary)" : "3px solid transparent",
 color: activeTab === "email" ? "var(--ip-ink)" : "var(--ip-muted)",
 fontWeight: 700,
 fontSize: 14,
 cursor: "pointer",
 display: "flex",
 alignItems: "center",
 gap: 8,
 }}
 >
          <span><UiIcon name="mail" size={16} /></span>
          <span>Custom Drag &amp; Drop Email Designer</span>
          <span style={{ fontSize: 11, background: "var(--ip-surface-2)", padding: "2px 8px", borderRadius: 10, color: "var(--ip-muted)", fontWeight: 800 }}>
 {emailTemplates.length}
          </span>
        </button>

        <button
 type="button"
 onClick={() => setActiveTab("bots")}
 style={{
 padding: "12px 22px",
 background: "none",
 border: "none",
 borderBottom: activeTab === "bots" ? "3px solid var(--ip-primary)" : "3px solid transparent",
 color: activeTab === "bots" ? "var(--ip-ink)" : "var(--ip-muted)",
 fontWeight: 700,
 fontSize: 14,
 cursor: "pointer",
 display: "flex",
 alignItems: "center",
 gap: 8,
 }}
 >
          <span><UiIcon name="cpu" size={16} /></span>
          <span>PulseFlow Conversational Bot Builder</span>
          <span style={{ fontSize: 11, background: "var(--ip-secondary-soft)", padding: "2px 8px", borderRadius: 10, color: "var(--ip-info)", fontWeight: 800 }}>
 {bots.length}
          </span>
        </button>

        <button
 type="button"
 onClick={() => setActiveTab("broadcast")}
 style={{
 padding: "12px 22px",
 background: "none",
 border: "none",
 borderBottom: activeTab === "broadcast" ? "3px solid var(--ip-primary)" : "3px solid transparent",
 color: activeTab === "broadcast" ? "var(--ip-ink)" : "var(--ip-muted)",
 fontWeight: 700,
 fontSize: 14,
 cursor: "pointer",
 display: "flex",
 alignItems: "center",
 gap: 8,
 }}
 >
          <span><UiIcon name="rocket" size={16} /></span>
          <span>Outreach</span>
        </button>
      </div>

 {/* =====================================================================
 TAB 1: WHATSAPP META TEMPLATE BUILDER & SMARTPHONE MOCKUP
 ===================================================================== */}
 {activeTab === "whatsapp" && (
        <div className={workspace.threeColumns}>
 {/* List of Templates */}
          <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 14, padding: 18, boxShadow: "0 2px 8px rgba(0,0,0,0.03)" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14 }}>
              <span style={{ fontWeight: 800, fontSize: 14, color: "var(--ip-ink)" }}>Official Templates ({waTemplates.length})</span>
              <button
 type="button"
 onClick={() => {
 const newT: WhatsAppTemplate = {
 id: `draft_${Date.now()}`,
 name: `new_campaign_template_${waTemplates.length + 1}`,
 category: "MARKETING",
 language: "en_US",
 header_type: "NONE",
 body_text: "Hello {{1}}, warm greetings from InsightPilots! We noticed {{2}} is expanding operations. Would you like to review our brief?",
 buttons: [
 {"type": "QUICK_REPLY", "text": "Schedule 15m Demo"},
 {"type": "URL", "text": "View Portal", "url": "https://insightpilots.demo"},
 ],
 meta_status: "draft",
 quality_rating: "UNKNOWN",
 created_at: new Date().toISOString(),
 };
 setWaTemplates([newT, ...waTemplates]);
 setSelectedWa(newT);
 }}
 style={{
 padding: "5px 12px",
 background: "var(--ip-primary)",
 color: "var(--ip-on-primary)",
 border: "none",
 borderRadius: 6,
 fontSize: 12,
 fontWeight: 700,
 cursor: "pointer",
 }}
 >
 + New Template
              </button>
            </div>

            <div style={{ display: "flex", flexDirection: "column", gap: 8, maxHeight: 620, overflowY: "auto" }}>
 {waTemplates.map((t) => (
                <div
 key={t.id}
 onClick={() => setSelectedWa(t)}
 style={{
 padding: 12,
 borderRadius: 10,
 border: selectedWa?.id === t.id ? "2px solid var(--ip-primary)" : "1px solid var(--ip-line)",
 background: selectedWa?.id === t.id ? "var(--ip-success-soft)" : "var(--ip-paper)",
 cursor: "pointer",
 transition: "all 0.15s ease",
 }}
 >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 4 }}>
                    <span style={{ fontWeight: 700, fontSize: 13, color: "var(--ip-ink)" }}>{t.name}</span>
                    <span
 style={{
 fontSize: 10,
 fontWeight: 800,
 padding: "2px 6px",
 borderRadius: 4,
 background: t.meta_status === "approved" ? "var(--ip-success-soft)" : "var(--ip-warning-soft)",
 color: t.meta_status === "approved" ? "var(--ip-success)" : "var(--ip-warning)",
 textTransform: "uppercase",
 }}
 >
 {t.meta_status === "in_review" ? "In review" : t.meta_status.replaceAll("_", " ")}
                    </span>
                  </div>
                  <div style={{ fontSize: 11.5, color: "var(--ip-muted)" }}>
 {t.category} • {t.language}
                  </div>
                </div>
 ))}
            </div>
          </div>

 {/* Editor Form */}
 {selectedWa && (
            <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 14, padding: 24, boxShadow: "0 2px 8px rgba(0,0,0,0.03)" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 20, flexWrap: "wrap", gap: 12 }}>
                <div>
                  <h3 style={{ margin: 0, fontSize: 18, fontWeight: 800, color: "var(--ip-ink)" }}>
 WhatsApp template editor
                  </h3>
                  <span style={{ fontSize: 12.5, color: "var(--ip-muted)" }}>
 Draft a message and check its review status with Meta.
                  </span>
                </div>
                <div style={{ display: "flex", gap: 8 }}>
                  <button
 type="button"
 disabled={saving || metaBusy || waLinked}
 onClick={handleSaveWaTemplate}
 style={{
 padding: "8px 14px",
 background: "var(--ip-ink)",
 color: "var(--ip-on-primary)",
 border: "none",
 borderRadius: 8,
 fontSize: 12.5,
 fontWeight: 700,
 cursor: "pointer",
 }}
 >
 {saving ? "Saving..." : "Save Template"}
                  </button>
                  {canManageMeta && <button
                    type="button"
                    disabled={metaBusy || saving || (!waLinked && !waSaved)}
                    onClick={() => void runMetaOperation(selectedWa, waLinked)}
                  >
                    {metaBusy ? "Checking with Meta…" : waLinked ? "Refresh Meta status" : "Submit to Meta"}
                  </button>}
                </div>
              </div>
              <div style={{ background: "var(--ip-paper)", border: "1px solid var(--ip-line)", borderRadius: 10, padding: 14, marginBottom: 20, fontSize: 13 }}>
                <strong>{waLinked ? "Meta review status" : "Local draft"}</strong>
                {waLinked ? (
                  <p style={{ marginBottom: 0 }}>
                    {selectedWa.meta_status === "in_review" ? "In review" : selectedWa.meta_status.replaceAll("_", " ")}.
                    {selectedWa.quality_rating !== "UNKNOWN" ? ` Quality rating from Meta: ${selectedWa.quality_rating}.` : ""}
                    {" "}Edit submitted templates in WhatsApp Manager.
                  </p>
                ) : (
                  <p>Save the draft before submitting. Add sample values for numbered placeholders and connect a WhatsApp Business Account in <Link href="/settings/integrations">Integrations</Link>.</p>
                )}
                {canManageMeta && !waLinked && (
                  <>
                    {selectedWa.header_type === "TEXT" && selectedWa.header_content?.includes("{{1}}") && (
                      <label>Sample header value<input value={headerExample} onChange={(event) => setHeaderExample(event.target.value)} maxLength={100} /></label>
                    )}
                    {bodyPlaceholderNumbers.map(number => (
                      <label key={number}>Sample body value {number}
                        <input value={bodyExamples[number] || ""} onChange={(event) => setBodyExamples(previous => ({ ...previous, [number]: event.target.value }))} maxLength={100} />
                      </label>
                    ))}
                  </>
                )}
                {metaNotice && <p role="status" style={{ marginBottom: 0 }}>{metaNotice}</p>}
              </div>
              <fieldset disabled={waLinked || metaBusy} style={{ margin: 0, padding: 0, border: 0, minWidth: 0 }}>
              <div className={workspace.templateFields}>
                <div>
                  <label style={{ display: "block", fontSize: 12, fontWeight: 700, color: "var(--ip-muted)", marginBottom: 4 }}>
 Template Key (snake_case)
                  </label>
                  <input
 type="text"
 value={selectedWa.name}
 disabled={!selectedWa.id.startsWith("draft_")}
 onChange={(e) => setSelectedWa({ ...selectedWa, name: e.target.value.toLowerCase().replace(/\s+/g, "_") })}
 style={{ width: "100%", padding: "8px 12px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 13, color: "var(--ip-ink)" }}
                  />
                </div>
                <div>
                  <label style={{ display: "block", fontSize: 12, fontWeight: 700, color: "var(--ip-muted)", marginBottom: 4 }}>
 Meta Category
                  </label>
                  <select
 value={selectedWa.category}
 onChange={(e) => setSelectedWa({ ...selectedWa, category: e.target.value as any })}
 style={{ width: "100%", padding: "8px 12px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 13, color: "var(--ip-ink)" }}
 >
                    <option value="MARKETING">MARKETING (Offers, Catalogs, Product Announcements)</option>
                    <option value="UTILITY">UTILITY (Order Confirmations, SLA Updates, Account Invoices)</option>
                    <option value="AUTHENTICATION">AUTHENTICATION (One-Time Passwords &amp; Verification)</option>
                  </select>
                </div>
              </div>

 {/* Header Configuration */}
              <div style={{ marginBottom: 16 }}>
                <label style={{ display: "block", fontSize: 12, fontWeight: 700, color: "var(--ip-muted)", marginBottom: 4 }}>
 Header Media Format (Optional)
                </label>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 160px), 1fr))", gap: 12 }}>
                  <select
 value={selectedWa.header_type}
 onChange={(e) => setSelectedWa({ ...selectedWa, header_type: e.target.value as any })}
 style={{ padding: "8px 12px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 13, color: "var(--ip-ink)" }}
 >
                    <option value="NONE">None (Plain Body)</option>
                    <option value="TEXT">Text Heading</option>
                    <option value="IMAGE">Image Header (PNG/JPG)</option>
                    <option value="DOCUMENT">PDF Document Attachment</option>
                    <option value="VIDEO">Video MP4</option>
                  </select>
 {selectedWa.header_type !== "NONE" && (
                    <input
 type="text"
 placeholder="Header headline text or media asset URL..."
 value={selectedWa.header_content || ""}
 onChange={(e) => setSelectedWa({ ...selectedWa, header_content: e.target.value })}
 style={{ padding: "8px 12px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 13, color: "var(--ip-ink)" }}
                    />
 )}
                </div>
              </div>

 {/* Body Text Area */}
              <div style={{ marginBottom: 16 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
                  <label style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-muted)" }}>
 Message Body (Supports liquid merge tags: &#123;&#123;1&#125;&#125;, &#123;&#123;2&#125;&#125;)
                  </label>
                  <div style={{ display: "flex", gap: 6 }}>
                    <button
 type="button"
 onClick={() => setSelectedWa({ ...selectedWa, body_text: selectedWa.body_text + " {{1}}" })}
 style={{ padding: "3px 8px", fontSize: 11, background: "var(--ip-primary-soft)", color: "var(--ip-primary)", border: "1px solid var(--ip-line-strong)", borderRadius: 4, cursor: "pointer", fontWeight: 700 }}
 >
 + &#123;&#123;1&#125;&#125; Name
                    </button>
                    <button
 type="button"
 onClick={() => setSelectedWa({ ...selectedWa, body_text: selectedWa.body_text + " {{2}}" })}
 style={{ padding: "3px 8px", fontSize: 11, background: "var(--ip-primary-soft)", color: "var(--ip-primary)", border: "1px solid var(--ip-line-strong)", borderRadius: 4, cursor: "pointer", fontWeight: 700 }}
 >
 + &#123;&#123;2&#125;&#125; Company
                    </button>
                    <button
 type="button"
 onClick={() => setSelectedWa({ ...selectedWa, body_text: selectedWa.body_text + " {{3}}" })}
 style={{ padding: "3px 8px", fontSize: 11, background: "var(--ip-primary-soft)", color: "var(--ip-primary)", border: "1px solid var(--ip-line-strong)", borderRadius: 4, cursor: "pointer", fontWeight: 700 }}
 >
 + &#123;&#123;3&#125;&#125; Product / Amount
                    </button>
                  </div>
                </div>
                <textarea
 rows={6}
 value={selectedWa.body_text}
 onChange={(e) => setSelectedWa({ ...selectedWa, body_text: e.target.value })}
 style={{ width: "100%", padding: "10px 12px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", fontSize: 13.5, color: "var(--ip-ink)", lineHeight: 1.5 }}
                />
              </div>

 {/* Footer text */}
              <div style={{ marginBottom: 16 }}>
                <label style={{ display: "block", fontSize: 12, fontWeight: 700, color: "var(--ip-muted)", marginBottom: 4 }}>
 Footer Text (Opt-out or company disclaimer)
                </label>
                <input
 type="text"
 value={selectedWa.footer_text || ""}
 onChange={(e) => setSelectedWa({ ...selectedWa, footer_text: e.target.value })}
 style={{ width: "100%", padding: "8px 12px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 13, color: "var(--ip-ink)" }}
 placeholder="e.g. Reply STOP to unsubscribe • InsightPilots"
                />
              </div>

 {/* Interactive Buttons */}
              <div>
                <label style={{ display: "block", fontSize: 12, fontWeight: 700, color: "var(--ip-muted)", marginBottom: 6 }}>
 Interactive Action Buttons (Up to 3 Quick Replies or Call-to-Actions)
                </label>
                <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
 {selectedWa.buttons.map((b, idx) => (
                    <div key={idx} style={{ display: "flex", gap: 8, alignItems: "center" }}>
                      <select
 value={b.type}
 onChange={(e) => {
 const updated = selectedWa.buttons.map(button => ({ ...button }));
 updated[idx].type = e.target.value as WhatsAppButton["type"];
 setSelectedWa({ ...selectedWa, buttons: updated });
 }}
 style={{ width: 130, padding: "6px 8px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 12 }}
 >
                        <option value="QUICK_REPLY">Quick Reply</option>
                        <option value="URL">Website URL</option>
                        <option value="PHONE_NUMBER">Phone Call</option>
                      </select>
                      <input
 type="text"
 placeholder="Button Text"
 value={b.text}
 onChange={(e) => {
 const updated = selectedWa.buttons.map(button => ({ ...button }));
 updated[idx].text = e.target.value;
 setSelectedWa({ ...selectedWa, buttons: updated });
 }}
 style={{ flex: 1, padding: "6px 10px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 12.5 }}
                      />
 {b.type === "URL" && (
                        <input
 type="text"
 placeholder="https://..."
 value={b.url || ""}
 onChange={(e) => {
 const updated = selectedWa.buttons.map(button => ({ ...button }));
 updated[idx].url = e.target.value;
 setSelectedWa({ ...selectedWa, buttons: updated });
 }}
 style={{ flex: 1, padding: "6px 10px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 12.5 }}
                        />
 )}
 {b.type === "PHONE_NUMBER" && (
                        <input
 type="text"
 placeholder="+91-..."
 value={b.phone_number || ""}
 onChange={(e) => {
 const updated = selectedWa.buttons.map(button => ({ ...button }));
 updated[idx].phone_number = e.target.value;
 setSelectedWa({ ...selectedWa, buttons: updated });
 }}
 style={{ width: 140, padding: "6px 10px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 12.5 }}
                        />
 )}
                      <button
 type="button"
 onClick={() => {
 const updated = selectedWa.buttons.filter((_, i) => i !== idx);
 setSelectedWa({ ...selectedWa, buttons: updated });
 }}
 style={{ background: "var(--ip-error-soft)", border: "1px solid var(--ip-error-soft)", color: "var(--ip-error)", padding: "6px 10px", borderRadius: 6, cursor: "pointer" }}
 >
 ✕
                      </button>
                    </div>
 ))}
 {selectedWa.buttons.length < 3 && (
                    <button
 type="button"
 onClick={() => {
 setSelectedWa({
 ...selectedWa,
 buttons: [...selectedWa.buttons, { type: "QUICK_REPLY", text: "Schedule 15m Demo" }],
 });
 }}
 style={{ padding: "8px 12px", background: "var(--ip-surface-2)", border: "1px dashed var(--ip-line-strong)", borderRadius: 6, fontSize: 12, fontWeight: 700, color: "var(--ip-muted)", cursor: "pointer" }}
 >
 + Add Action Button
                    </button>
 )}
                </div>
              </div>
              </fieldset>
            </div>
 )}

 {/* Right Column: Realistic WhatsApp Smartphone Mockup */}
 {selectedWa && (
            <div style={{ position: "sticky", top: 20 }}>
              <div
 style={{
 width: "100%",
 maxWidth: 360,
 height: 640,
 background: "#e5ddd5",
 backgroundImage: "radial-gradient(#d1d7db 1px, transparent 1px)",
 backgroundSize: "16px 16px",
 borderRadius: 36,
 border: "10px solid #1e293b",
 boxShadow: "0 20px 40px rgba(15, 23, 42, 0.25)",
 display: "flex",
 flexDirection: "column",
 overflow: "hidden",
 }}
 >
 {/* Smartphone Top Notch & WhatsApp App Header */}
                <div style={{ background: "#075e54", color: "#ffffff", padding: "14px 16px", display: "flex", alignItems: "center", gap: 10 }}>
                  <div style={{ width: 34, height: 34, borderRadius: "50%", background: "#128c7e", display: "flex", alignItems: "center", justifyContent: "center", fontWeight: 800, fontSize: 14 }}>
 R
                  </div>
                  <div>
                    <div style={{ fontWeight: 700, fontSize: 14, display: "flex", alignItems: "center", gap: 4 }}>
                      <span>InsightPilots Enterprise</span>
                      <span style={{ fontSize: 11 }}><UiIcon name="dot" size={16} /></span>
                    </div>
                    <div style={{ fontSize: 10.5, color: "#bbf7d0" }}>Template preview</div>
                  </div>
                </div>

 {/* WhatsApp Chat Body */}
                <div style={{ flex: 1, padding: 14, overflowY: "auto" }}>
                  <div style={{ textAlign: "center", margin: "8px 0 14px 0" }}>
                    <span style={{ background: "#ffffff", padding: "3px 10px", borderRadius: 6, fontSize: 10.5, color: "#64748b", boxShadow: "0 1px 2px rgba(0,0,0,0.06)" }}>
 TODAY
                    </span>
                  </div>

 {/* WhatsApp Message Bubble */}
                  <div
 style={{
 background: "#ffffff",
 borderRadius: "0 12px 12px 12px",
 padding: "10px 12px",
 boxShadow: "0 1px 2px rgba(0, 0, 0, 0.12)",
 position: "relative",
 marginBottom: 10,
 }}
 >
 {/* Header */}
 {selectedWa.header_type === "TEXT" && selectedWa.header_content && (
                      <div style={{ fontWeight: 800, color: "#0f172a", fontSize: 13, marginBottom: 6 }}>
 {selectedWa.header_content}
                      </div>
 )}
 {selectedWa.header_type === "DOCUMENT" && (
                      <div style={{ display: "flex", alignItems: "center", gap: 8, background: "#f8fafc", padding: 8, borderRadius: 6, marginBottom: 6, border: "1px solid #e2e8f0" }}>
                        <span style={{ fontSize: 20 }}><UiIcon name="file" size={16} /></span>
                        <span style={{ fontSize: 11, fontWeight: 700, color: "#0f172a" }}>Product_Catalog_Specification.pdf</span>
                      </div>
 )}

 {/* Body with simulated variable replacements */}
                    <div style={{ fontSize: 12.5, color: "#1e293b", lineHeight: 1.5, whiteSpace: "pre-wrap" }}>
 {selectedWa.body_text
 .replace("{{1}}", "Tharun JS")
 .replace("{{2}}", "Apex Logistics Ltd")
 .replace("{{3}}", "₹ 4,95,000")}
                    </div>

 {/* Footer */}
 {selectedWa.footer_text && (
                      <div style={{ fontSize: 10, color: "#94a3b8", marginTop: 6 }}>
 {selectedWa.footer_text}
                      </div>
 )}

 {/* Timestamp & Double Blue Ticks */}
                    <div style={{ display: "flex", justifyContent: "flex-end", alignItems: "center", gap: 3, marginTop: 4 }}>
                      <span style={{ fontSize: 10, color: "#94a3b8" }}>11:42 AM</span>
                      <span style={{ fontSize: 11, color: "#38bdf8", fontWeight: 800 }}><UiIcon name="check" size={12} /><UiIcon name="check" size={12} /></span>
                    </div>
                  </div>

 {/* Buttons below bubble */}
 {selectedWa.buttons.map((b, idx) => (
                    <div
 key={idx}
 style={{
 background: "#ffffff",
 color: "#00a884",
 textAlign: "center",
 padding: "8px 12px",
 borderRadius: 8,
 fontSize: 12.5,
 fontWeight: 700,
 boxShadow: "0 1px 2px rgba(0, 0, 0, 0.08)",
 marginBottom: 6,
 cursor: "pointer",
 }}
 >
 {b.type === "URL" ? " " : b.type === "PHONE_NUMBER" ? " " : ""}
 {b.text}
                    </div>
 ))}
                </div>
              </div>
            </div>
 )}
        </div>
 )}

 {/* =====================================================================
 TAB 2: CUSTOM VISUAL DRAG & DROP EMAIL BUILDER
 ===================================================================== */}
 {activeTab === "email" && selectedEmail && (
        <div className={workspace.twoColumns}>
 {/* Email Template Selector & Block Palette */}
          <div style={{ background: "#ffffff", border: "1px solid #e2e8f0", borderRadius: 14, padding: 18, boxShadow: "0 2px 8px rgba(0,0,0,0.03)" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
              <span style={{ fontWeight: 800, fontSize: 14, color: "#0f172a" }}>
 Email Sequences ({emailTemplates.length})
              </span>
              <button
 type="button"
 onClick={() => {
 const newE: CustomEmailTemplate = {
 id: `draft_${Date.now()}`,
 name: `New Outreach Campaign #${emailTemplates.length + 1}`,
 subject: "Exclusive Proposal for {{company_name}}",
 preheader: "Prepared for executive evaluation",
 category: "outreach",
 blocks: [
 { id: "b1", type: "header", content: { logo_text: "INSIGHT PILOTS", tagline: "Autonomous Revenue Operating System" } },
 { id: "b2", type: "hero", content: { headline: "Accelerate Revenue & Customer Conversions", subheadline: "Purpose-built for leadership at {{company_name}}." } },
 { id: "b3", type: "text", content: { body: "Dear {{first_name}},\n\nWe prepared a custom benchmark analyzing {{company_name}}'s current revenue operations. Our platform consolidates CPQ quoting, automated WhatsApp bots, and Razorpay subscription settlements into one cohesive operating system." } },
 { id: "b4", type: "button", content: { button_text: "Review interactive proposal", url: "http://localhost:3000/deal-rooms", color: "#4f46e5" } },
 { id: "b5", type: "signature", content: { name: "{{sender_name}}", title: "VP of Enterprise Solutions", company: "InsightPilots" } },
 { id: "b6", type: "footer", content: { disclaimer: "You received this email because of your business relationship with InsightPilots. Click here to unsubscribe." } },
 ],
 is_active: true,
 };
 setEmailTemplates([newE, ...emailTemplates]);
 setSelectedEmail(newE);
 }}
 style={{ padding: "4px 10px", background: "#4f46e5", color: "#ffffff", border: "none", borderRadius: 6, fontSize: 12, fontWeight: 700, cursor: "pointer" }}
 >
 + New
              </button>
            </div>

            <div style={{ display: "flex", flexDirection: "column", gap: 8, marginBottom: 20 }}>
 {emailTemplates.map((t) => (
                <div
 key={t.id}
 onClick={() => setSelectedEmail(t)}
 style={{
 padding: 10,
 borderRadius: 8,
 border: selectedEmail.id === t.id ? "2px solid #4f46e5" : "1px solid #e2e8f0",
 background: selectedEmail.id === t.id ? "#eef2ff" : "#faf8f5",
 cursor: "pointer",
 }}
 >
                  <div style={{ fontWeight: 700, fontSize: 13, color: "#0f172a" }}>{t.name}</div>
                  <div style={{ fontSize: 11.5, color: "#64748b" }}>{t.category}</div>
                </div>
 ))}
            </div>

            <hr style={{ border: "none", borderTop: "1px solid #e2e8f0", margin: "16px 0" }} />
            <span style={{ fontWeight: 800, fontSize: 13, color: "#334155", display: "block", marginBottom: 10 }}>
 Block Library (Click to Append):
            </span>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
              <button
 type="button"
 onClick={() => {
 const newB: EmailBlock = { id: `b_${Date.now()}`, type: "hero", content: { headline: "New Announcement", subheadline: "Subtitle here" } };
 setSelectedEmail({ ...selectedEmail, blocks: [...selectedEmail.blocks, newB] });
 }}
 style={{ padding: "8px", background: "#f8fafc", border: "1px solid #cbd5e1", borderRadius: 6, fontSize: 11.5, fontWeight: 650, cursor: "pointer" }}
 >
 + Hero Block
              </button>
              <button
 type="button"
 onClick={() => {
 const newB: EmailBlock = { id: `b_${Date.now()}`, type: "text", content: { body: "Custom paragraph text goes here with {{company_name}}." } };
 setSelectedEmail({ ...selectedEmail, blocks: [...selectedEmail.blocks, newB] });
 }}
 style={{ padding: "8px", background: "#f8fafc", border: "1px solid #cbd5e1", borderRadius: 6, fontSize: 11.5, fontWeight: 650, cursor: "pointer" }}
 >
 + Text Body
              </button>
              <button
 type="button"
 onClick={() => {
 const newB: EmailBlock = { id: `b_${Date.now()}`, type: "button", content: { button_text: "Schedule call", url: "http://localhost:3000/deal-rooms", color: "#4f46e5" } };
 setSelectedEmail({ ...selectedEmail, blocks: [...selectedEmail.blocks, newB] });
 }}
 style={{ padding: "8px", background: "#f8fafc", border: "1px solid #cbd5e1", borderRadius: 6, fontSize: 11.5, fontWeight: 650, cursor: "pointer" }}
 >
 + CTA Button
              </button>
              <button
 type="button"
 onClick={() => {
 const newB: EmailBlock = { id: `b_${Date.now()}`, type: "quote", content: { quote: "InsightPilots reduced our customer acquisition cycle by 65%.", author: "CFO, Global Haulage" } };
 setSelectedEmail({ ...selectedEmail, blocks: [...selectedEmail.blocks, newB] });
 }}
 style={{ padding: "8px", background: "#f8fafc", border: "1px solid #cbd5e1", borderRadius: 6, fontSize: 11.5, fontWeight: 650, cursor: "pointer" }}
 >
 + Quote Box
              </button>
              <button
 type="button"
 onClick={() => {
 const newB: EmailBlock = { id: `b_${Date.now()}`, type: "signature", content: { name: "{{sender_name}}", title: "VP of Enterprise", company: "InsightPilots Enterprise" } };
 setSelectedEmail({ ...selectedEmail, blocks: [...selectedEmail.blocks, newB] });
 }}
 style={{ padding: "8px", background: "#f8fafc", border: "1px solid #cbd5e1", borderRadius: 6, fontSize: 11.5, fontWeight: 650, cursor: "pointer" }}
 >
 + Signature
              </button>
              <button
 type="button"
 onClick={() => {
 const newB: EmailBlock = { id: `b_${Date.now()}`, type: "footer", content: { disclaimer: "Confidential communication for {{company_name}}. Unsubscribe anytime." } };
 setSelectedEmail({ ...selectedEmail, blocks: [...selectedEmail.blocks, newB] });
 }}
 style={{ padding: "8px", background: "#f8fafc", border: "1px solid #cbd5e1", borderRadius: 6, fontSize: 11.5, fontWeight: 650, cursor: "pointer" }}
 >
 + Legal Footer
              </button>
            </div>
          </div>

 {/* Visual Canvas & Device Preview */}
          <div style={{ background: "#ffffff", border: "1px solid #e2e8f0", borderRadius: 14, padding: 24, boxShadow: "0 2px 8px rgba(0,0,0,0.03)" }}>
 {/* Top Toolbar */}
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 20, flexWrap: "wrap", gap: 12 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <span style={{ fontSize: 13, fontWeight: 700, color: "#475569" }}>Preview Device:</span>
                <button
 type="button"
 onClick={() => setEmailDevice("desktop")}
 style={{
 padding: "6px 12px",
 background: emailDevice === "desktop" ? "#0f172a" : "#f1f5f9",
 color: emailDevice === "desktop" ? "#ffffff" : "#475569",
 border: "none",
 borderRadius: 6,
 fontSize: 12,
 fontWeight: 700,
 cursor: "pointer",
 }}
 >
 Desktop (640px)
                </button>
                <button
 type="button"
 onClick={() => setEmailDevice("mobile")}
 style={{
 padding: "6px 12px",
 background: emailDevice === "mobile" ? "#0f172a" : "#f1f5f9",
 color: emailDevice === "mobile" ? "#ffffff" : "#475569",
 border: "none",
 borderRadius: 6,
 fontSize: 12,
 fontWeight: 700,
 cursor: "pointer",
 }}
 >
 Mobile (375px)
                </button>
              </div>

              <div style={{ display: "flex", gap: 8 }}>
                <button
 type="button"
 onClick={() => setShowHtmlCode(!showHtmlCode)}
 style={{ padding: "6px 12px", background: "#f8fafc", border: "1px solid #cbd5e1", borderRadius: 6, fontSize: 12, fontWeight: 600, cursor: "pointer" }}
 >
 {showHtmlCode ? "Visual Editor" : "View HTML Source"}
                </button>

                <button
 type="button"
 disabled={saving}
 onClick={handleSaveEmailTemplate}
 style={{ padding: "6px 16px", background: "#4f46e5", color: "#ffffff", border: "none", borderRadius: 6, fontSize: 12.5, fontWeight: 700, cursor: "pointer" }}
 >
 {saving ? "Saving..." : "Save Template"}
                </button>
                <button
                  type="button" className="secondary"
                  disabled={checkingEmail || !selectedEmail || selectedEmail.id.startsWith("draft_") ||
                    JSON.stringify(selectedEmail) !== JSON.stringify(emailTemplates.find(item => item.id === selectedEmail.id))}
                  onClick={() => void checkEmail(selectedEmail)}
                >{checkingEmail ? "Checking…" : "Check saved email"}</button>
              </div>
            {emailChecks && <section aria-label="Email quality checks" style={{ padding: 14, border: "1px solid #e2e8f0", borderRadius: 10, margin: "12px 0" }}>
              <h3 style={{ margin: "0 0 8px" }}>Email quality checks</h3>
              {emailChecks.warnings.length ? <ul>{emailChecks.warnings.map(warning => <li key={warning}>{warning}</li>)}</ul> : <p>No issues found in these checks.</p>}
              <p>Variables found: {emailChecks.variables_detected.join(", ") || "None"}</p>
              <p>Links are checked for valid formatting. Destination availability is unchecked.</p>
              <p>{emailChecks.open_tracking_note}</p>
            </section>}

            </div>

 {/* Subject Line & Preheader Inputs */}
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 14, marginBottom: 20 }}>
              <div>
                <label style={{ fontSize: 12, fontWeight: 700, color: "#475569", display: "block", marginBottom: 4 }}>
 Subject Line
                </label>
                <input
 type="text"
 value={selectedEmail.subject}
 onChange={(e) => setSelectedEmail({ ...selectedEmail, subject: e.target.value })}
 style={{ width: "100%", padding: "8px 12px", borderRadius: 6, border: "1px solid #cbd5e1", fontSize: 13, color: "#0f172a" }}
                />
              </div>
              <div>
                <label style={{ fontSize: 12, fontWeight: 700, color: "#475569", display: "block", marginBottom: 4 }}>
 Preheader Text
                </label>
                <input
 type="text"
 value={selectedEmail.preheader || ""}
 onChange={(e) => setSelectedEmail({ ...selectedEmail, preheader: e.target.value })}
 style={{ width: "100%", padding: "8px 12px", borderRadius: 6, border: "1px solid #cbd5e1", fontSize: 13, color: "#0f172a" }}
                />
              </div>
            </div>

 {/* Visual Canvas Container */}
            <div style={{ background: "#f8fafc", padding: "30px 10px", borderRadius: 12, border: "1px solid #e2e8f0", display: "flex", justifyContent: "center" }}>
              <div
 style={{
 width: emailDevice === "desktop" ? "100%" : 375,
 maxWidth: emailDevice === "desktop" ? 640 : 375,
 background: "#ffffff",
 borderRadius: 12,
 border: "1px solid #e2e8f0",
 boxShadow: "0 6px 20px rgba(15, 23, 42, 0.08)",
 overflow: "hidden",
 transition: "all 0.2s ease",
 }}
 >
 {selectedEmail.blocks.map((block, idx) => (
                  <div
 key={block.id}
 style={{
 position: "relative",
 borderBottom: "1px dashed #e2e8f0",
 padding: 18,
 background: "#ffffff",
 }}
 >
                    <button
 type="button"
 onClick={() => {
 const updated = selectedEmail.blocks.filter((_, i) => i !== idx);
 setSelectedEmail({ ...selectedEmail, blocks: updated });
 }}
 style={{ position: "absolute", right: 8, top: 8, background: "#fee2e2", border: "none", color: "#991b1b", width: 22, height: 22, borderRadius: "50%", cursor: "pointer", fontSize: 11, fontWeight: 800 }}
 >
 ✕
                    </button>

 {block.type === "header" && (
                      <div style={{ background: "#0f172a", color: "#ffffff", padding: "16px 20px", borderRadius: 8, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                        <span style={{ fontWeight: 800, fontSize: 16 }}>{block.content.logo_text || "InsightPilots"}</span>
                        <span style={{ fontSize: 11, color: "#94a3b8" }}>{block.content.tagline || "Enterprise GTM"}</span>
                      </div>
 )}

 {block.type === "hero" && (
                      <div style={{ background: "linear-gradient(135deg, #eef2ff 0%, #e0e7ff 100%)", padding: 22, borderRadius: 10 }}>
                        <h2 style={{ fontSize: 20, fontWeight: 800, color: "#1e1b4b", margin: "0 0 6px 0" }}>
 {block.content.headline}
                        </h2>
                        <p style={{ fontSize: 13.5, color: "#4338ca", margin: 0 }}>
 {block.content.subheadline}
                        </p>
                      </div>
 )}

 {block.type === "text" && (
                      <textarea
 rows={4}
 value={block.content.body}
 onChange={(e) => {
 const updated = [...selectedEmail.blocks];
 updated[idx].content.body = e.target.value;
 setSelectedEmail({ ...selectedEmail, blocks: updated });
 }}
 style={{ width: "100%", padding: 10, borderRadius: 6, border: "1px solid #cbd5e1", fontSize: 13.5, color: "#1e293b", lineHeight: 1.6 }}
                      />
 )}

 {block.type === "button" && (
                      <div style={{ textAlign: "center", padding: "12px 0" }}>
                        <span
 style={{
 display: "inline-block",
 padding: "10px 24px",
 background: block.content.color || "#4f46e5",
 color: "#ffffff",
 borderRadius: 8,
 fontWeight: 700,
 fontSize: 13.5,
 boxShadow: "0 2px 8px rgba(79, 70, 229, 0.3)",
 }}
 >
 {block.content.button_text}
                        </span>
                      </div>
 )}

 {block.type === "quote" && (
                      <div style={{ background: "#f8fafc", borderLeft: "4px solid #4f46e5", padding: "12px 16px", borderRadius: "0 8px 8px 0" }}>
                        <p style={{ fontStyle: "italic", margin: "0 0 4px 0", color: "#334155", fontSize: 13 }}>
 &ldquo;{block.content.quote}&rdquo;
                        </p>
                        <span style={{ fontSize: 11.5, fontWeight: 700, color: "#64748b" }}>
 — {block.content.author}
                        </span>
                      </div>
 )}

 {block.type === "signature" && (
                      <div style={{ padding: "8px 0", borderTop: "1px solid #f1f5f9", marginTop: 4 }}>
                        <div style={{ fontWeight: 800, color: "#0f172a", fontSize: 14 }}>{block.content.name}</div>
                        <div style={{ color: "#64748b", fontSize: 12 }}>{block.content.title} • {block.content.company}</div>
                      </div>
 )}

 {block.type === "footer" && (
                      <div style={{ background: "#faf8f5", padding: 12, borderRadius: 6, fontSize: 11, color: "#64748b", textAlign: "center" }}>
 {block.content.disclaimer}
                      </div>
 )}
                  </div>
 ))}
              </div>
            </div>
          </div>
        </div>
 )}

 {/* =====================================================================
 TAB 3: PULSEFLOW BOT BUILDER & LIVE WHATSAPP CHAT EMULATOR
 ===================================================================== */}
 {activeTab === "bots" && selectedBot && (
        <div className={workspace.threeColumns}>
 {/* Bot Selector */}
          <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 14, padding: 18, boxShadow: "0 2px 8px rgba(0,0,0,0.03)" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14 }}>
              <span style={{ fontWeight: 800, fontSize: 14, color: "var(--ip-ink)" }}>
 Bot flows ({bots.length})
              </span>
              <button
 type="button"
 onClick={() => setShowCreateBotModal(true)}
 style={{ padding: "4px 10px", background: "var(--ip-primary)", color: "var(--ip-on-primary)", border: "none", borderRadius: 6, fontSize: 12, fontWeight: 700, cursor: "pointer" }}
 >
 + Create Bot
              </button>
            </div>

            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
 {bots.map((b) => (
                <button
 type="button"
 aria-pressed={selectedBot.id === b.id}
 key={b.id}
 onClick={() => {
 setSelectedBot(b);
 initBotChat(b);
 }}
 style={{
 display: "block",
 width: "100%",
 textAlign: "start",
 padding: 12,
 borderRadius: 10,
 border: selectedBot.id === b.id ? "2px solid var(--ip-primary)" : "1px solid var(--ip-line)",
 background: selectedBot.id === b.id ? "var(--ip-primary-soft)" : "var(--ip-paper)",
 cursor: "pointer",
 }}
 >
                  <span style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 4 }}>
                    <span style={{ fontWeight: 700, fontSize: 13, color: "var(--ip-ink)" }}>{b.name}</span>
                    <span style={{ fontSize: 10, background: "var(--ip-success-soft)", color: "var(--ip-success)", padding: "2px 6px", borderRadius: 4, fontWeight: 800 }}>
 KEY: {b.trigger_keyword}
                    </span>
                  </span>
                  <span style={{ fontSize: 11.5, color: "var(--ip-muted)" }}>
 {b.total_conversations} sessions • {b.resolved_by_bot} resolved
                  </span>
                </button>
 ))}
            </div>
          </div>

 {/* Node Flow Canvas */}
          <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 14, padding: 24, boxShadow: "0 2px 8px rgba(0,0,0,0.03)" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 18, flexWrap: "wrap", gap: 10 }}>
              <div>
                <h3 style={{ margin: 0, fontSize: 18, fontWeight: 800, color: "var(--ip-ink)" }}>
 PulseFlow Node Logic Tree: {selectedBot.name}
                </h3>
                <span style={{ fontSize: 12.5, color: "var(--ip-muted)" }}>
 Autonomous state machine triggered on inbound keyword: <strong>{selectedBot.trigger_keyword}</strong>
                </span>
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                <button
 type="button"
 onClick={() => setShowAddNodeModal(true)}
 style={{ padding: "6px 14px", background: "var(--ip-primary-soft)", border: "1px solid var(--ip-line-strong)", color: "var(--ip-primary)", borderRadius: 6, fontSize: 12, fontWeight: 700, cursor: "pointer" }}
 >
 + Add Logic Node
                </button>
                <button
 type="button"
 disabled={saving}
 onClick={handleSaveBot}
 style={{ padding: "6px 14px", background: "var(--ip-primary)", color: "var(--ip-on-primary)", border: "none", borderRadius: 6, fontSize: 12, fontWeight: 700, cursor: "pointer" }}
 >
 {saving ? "Saving..." : "Save Flow"}
                </button>
              </div>
            </div>

 {/* Node Tree */}
            <div className="explorer-workflow-canvas">
 {selectedBot.nodes.map((node, idx) => (
                <div
 key={node.id}
 className="explorer-workflow-node"
 data-node-type={node.type}
 >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <span className="explorer-node-index">
 {idx + 1}
                      </span>
                      <strong style={{ fontSize: 14, color: "var(--ip-ink)" }}>{node.title}</strong>
                    </div>
                    <span style={{ fontSize: 11, fontWeight: 800, background: "var(--ip-line)", color: "var(--ip-ink)", padding: "2px 8px", borderRadius: 4, textTransform: "uppercase" }}>
 {node.type}
                    </span>
                  </div>

 {node.type === "message" && (
                    <div style={{ fontSize: 13, color: "var(--ip-ink)", background: "var(--ip-surface)", padding: 10, borderRadius: 6, border: "1px solid var(--ip-line)" }}>
 {node.data.message}
                    </div>
 )}

 {node.type === "question" && (
                    <div style={{ fontSize: 13, color: "var(--ip-ink)", background: "var(--ip-surface)", padding: 10, borderRadius: 6, border: "1px solid var(--ip-line)" }}>
                      <div><strong>Question:</strong> {node.data.question}</div>
 {node.data.options && (
                        <div style={{ display: "flex", gap: 6, marginTop: 6, flexWrap: "wrap" }}>
 {node.data.options.map((opt: string, oi: number) => (
                            <span key={oi} style={{ fontSize: 11, background: "#f0fdf4", color: "var(--ip-success)", border: "1px solid #bbf7d0", padding: "2px 8px", borderRadius: 4 }}>
 {opt}
                            </span>
 ))}
                        </div>
 )}
                    </div>
 )}

 {node.type === "ai_agent" && (
                    <div style={{ fontSize: 12.5, color: "#4338ca", background: "#eef2ff", padding: 10, borderRadius: 6, border: "1px solid #c7d2fe" }}>
                       <strong>Sample knowledge reply:</strong> Shows a scripted reply for review.
                    </div>
 )}

 {node.type === "handoff" && (
                    <div style={{ fontSize: 12.5, color: "#991b1b", background: "#fef2f2", padding: 10, borderRadius: 6, border: "1px solid #fecaca" }}>
                       <strong>Live SDR Takeover:</strong> Shows a handoff message in the preview.
                    </div>
 )}

 {node.type === "booking" && (
                    <div style={{ fontSize: 12.5, color: "var(--ip-success)", background: "#f0fdf4", padding: 10, borderRadius: 6, border: "1px solid #bbf7d0" }}>
                       <strong>Booking preview:</strong> Shows the booking link included in the draft.
                    </div>
 )}
                  <NodeSettings node={node} nodes={selectedBot.nodes} update={updated => {
                    setSelectedBot({ ...selectedBot, nodes: selectedBot.nodes.map(item => item.id === updated.id ? updated : item) });
                  }} />
                </div>
 ))}
            </div>
          </div>

 {/* Right Pane: LIVE CHAT EMULATOR (Interactive WhatsApp Simulator) */}
          <div style={{ position: "sticky", top: 20 }}>
            <div
 style={{
 width: "100%",
 maxWidth: 360,
 height: 640,
 background: "#e5ddd5",
 backgroundImage: "radial-gradient(#d1d7db 1px, transparent 1px)",
 backgroundSize: "16px 16px",
 borderRadius: 36,
 border: "10px solid #0f172a",
 boxShadow: "0 20px 40px rgba(15, 23, 42, 0.25)",
 display: "flex",
 flexDirection: "column",
 overflow: "hidden",
 }}
 >
 {/* Phone Header */}
              <div style={{ background: "#075e54", color: "#ffffff", padding: "12px 14px", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <div style={{ width: 30, height: 30, borderRadius: "50%", background: "#128c7e", display: "flex", alignItems: "center", justifyContent: "center", fontWeight: 800, fontSize: 12 }}><UiIcon name="cpu" size={16} /></div>
                  <div>
                    <div style={{ fontWeight: 700, fontSize: 13 }}>Bot conversation preview</div>
                    <div style={{ fontSize: 10, color: "#bbf7d0" }}>Simulated conversation</div>
                  </div>
                </div>
                <button
 type="button"
 onClick={() => initBotChat(selectedBot)}
 style={{ background: "rgba(255,255,255,0.2)", border: "none", color: "#ffffff", padding: "3px 8px", borderRadius: 4, fontSize: 10.5, cursor: "pointer", fontWeight: 700 }}
 >
 Reset
                </button>
              </div>

 {/* Chat Thread */}
              <div style={{ flex: 1, padding: 12, overflowY: "auto", display: "flex", flexDirection: "column", gap: 10 }}>
 {chatMessages.map((msg, i) => (
                  <div
 key={i}
 style={{
 alignSelf: msg.sender === "user" ? "flex-end" : "flex-start",
 background: msg.sender === "user" ? "#d9fdd3" : "#ffffff",
 borderRadius: msg.sender === "user" ? "12px 12px 0 12px" : "0 12px 12px 12px",
 padding: "8px 12px",
 maxWidth: "85%",
 boxShadow: "0 1px 2px rgba(0,0,0,0.1)",
 fontSize: 12.5,
 color: "#1e293b",
 whiteSpace: "pre-wrap",
 position: "relative",
 }}
 >
                    <div>{msg.text}</div>
 {msg.buttons && (
                      <div style={{ marginTop: 6, display: "flex", flexDirection: "column", gap: 4 }}>
 {msg.buttons.map((b, bi) => (
                          <div
 key={bi}
 onClick={() => handleSendSimulatedMessage(b.title)}
 style={{ background: "#f0fdf4", color: "#00a884", padding: "4px 8px", borderRadius: 4, fontSize: 11, fontWeight: 700, textAlign: "center", cursor: "pointer" }}
 >
 {b.title}
                          </div>
 ))}
                      </div>
 )}
                    <div style={{ textAlign: "right", fontSize: 9.5, color: "#526A70", marginTop: 4 }}>
 {msg.time}
                    </div>
                  </div>
 ))}
 {isSimulating && (
                  <div style={{ alignSelf: "flex-start", background: "#ffffff", padding: "6px 12px", borderRadius: 8, fontSize: 11, color: "#64748b" }}>
 PulseFlow is typing...
                  </div>
 )}
              </div>

 {/* Quick Reply Pills */}
 {quickReplies.length > 0 && (
                <div style={{ padding: "6px 10px", background: "rgba(255,255,255,0.7)", display: "flex", gap: 6, overflowX: "auto" }}>
 {quickReplies.map((qr, qidx) => (
                    <button
 key={qidx}
 type="button"
 onClick={() => handleSendSimulatedMessage(qr)}
 style={{
 padding: "4px 10px",
 background: "#ffffff",
 color: "#00a884",
 border: "1px solid #bbf7d0",
 borderRadius: 14,
 fontSize: 11,
 fontWeight: 700,
 cursor: "pointer",
 whiteSpace: "nowrap",
 }}
 >
 {qr}
                    </button>
 ))}
                </div>
 )}

 {/* Chat Input Bar */}
              <div style={{ background: "#f0f2f5", padding: "8px 10px", display: "flex", gap: 6, alignItems: "center" }}>
                <input
 type="text"
 placeholder="Type message or trigger..."
 value={userInput}
 onChange={(e) => setUserInput(e.target.value)}
 onKeyDown={(e) => e.key === "Enter" && handleSendSimulatedMessage()}
 style={{ flex: 1, padding: "8px 12px", borderRadius: 20, border: "1px solid #cbd5e1", fontSize: 12.5 }}
                />
                <button
 type="button"
 aria-label="Send simulated message"
 onClick={() => handleSendSimulatedMessage()}
 style={{ width: 34, height: 34, borderRadius: "50%", background: "#00a884", color: "#ffffff", border: "none", cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center", fontWeight: 800 }}
 >
 <UiIcon name="arrowRight" size={14} />
                </button>
              </div>
            </div>
            <details open style={{ marginTop: 16, background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: 14 }}>
              <summary>Preview debugger</summary>
              <label><input type="checkbox" checked={singleStep} onChange={event => setSingleStep(event.target.checked)} /> Run one step at a time</label>
              {previewOutcome === "paused" && <button type="button" className="secondary" disabled={isSimulating} onClick={() => void handleSendSimulatedMessage("")}>Continue preview</button>}
              {previewOutcome && <p role="status">{previewOutcome.replaceAll("_", " ")}</p>}
              {trace.length > 0 && <ol>{trace.map((step, index) => (
                <li key={`${step.node_id}:${index}`}>{step.title || step.node_id} · {step.outcome.replaceAll("_", " ")}
                  {step.next_node_id && <span> → {selectedBot.nodes.find(item => item.id === step.next_node_id)?.title || step.next_node_id}</span>}
                </li>
              ))}</ol>}
              <h4>Captured variables</h4>
              {Object.keys(botSessionState.captured || {}).length ? (
                <dl>{Object.entries(botSessionState.captured || {}).map(([key, value]) => <React.Fragment key={key}><dt>{key}</dt><dd>{String(value)}</dd></React.Fragment>)}</dl>
              ) : <p>No answers captured yet.</p>}
            </details>
            {canPrepareReply && <InboxReplyDraft key={`${organization?.id}:${selectedBot.id}`} botId={selectedBot.id} />}
          </div>
        </div>
 )}

 {/* =====================================================================
 TAB 4: BROADCAST & CAMPAIGN DISPATCHER
 ===================================================================== */}
 {activeTab === "broadcast" && (
        <section style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 14, padding: 24 }}>
          <h2 style={{ marginTop: 0 }}>Send from your workspace</h2>
          <p style={{ color: "var(--ip-muted)" }}>Use your connected mailbox for email campaigns or open a customer conversation to reply on WhatsApp.</p>
          <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
            <Link href="/followups" className="button-link">Open email campaigns</Link>
            <Link href="/omnichannel" className="button-link secondary">Open conversations</Link>
          </div>
        </section>
 )}

 {/* CREATE NEW BOT MODAL */}
 {showCreateBotModal && (
        <div style={{ position: "fixed", inset: 0, background: "rgba(15,23,42,0.6)", backdropFilter: "blur(4px)", zIndex: 1000, display: "flex", alignItems: "center", justifyContent: "center", padding: 20 }}>
          <div style={{ background: "var(--ip-surface)", borderRadius: 16, width: "100%", maxWidth: 520, padding: 24, boxShadow: "0 20px 40px rgba(0,0,0,0.3)" }}>
            <h3 style={{ margin: "0 0 4px 0", fontSize: 18, fontWeight: 800, color: "var(--ip-ink)" }}>
 Create New PulseFlow Conversational Bot
            </h3>
            <p style={{ margin: "0 0 16px 0", fontSize: 13, color: "var(--ip-muted)" }}>
 Define the bot name and inbound keyword to launch autonomous conversations.
            </p>

            <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
              <div>
                <label style={{ display: "block", fontSize: 12, fontWeight: 700, color: "var(--ip-ink)", marginBottom: 4 }}>Bot Name</label>
                <input
 type="text"
 placeholder="e.g. Inbound Fleet Sales Assistant"
 value={newBotName}
 onChange={(e) => setNewBotName(e.target.value)}
 style={{ width: "100%", padding: "8px 12px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 13 }}
                />
              </div>

              <div>
                <label style={{ display: "block", fontSize: 12, fontWeight: 700, color: "var(--ip-ink)", marginBottom: 4 }}>Inbound Trigger Keyword</label>
                <input
 type="text"
 placeholder="e.g. DEMO, QUOTE, START, FLEET, GST"
 value={newBotKeyword}
 onChange={(e) => setNewBotKeyword(e.target.value.toUpperCase())}
 style={{ width: "100%", padding: "8px 12px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 13, fontWeight: 800 }}
                />
              </div>

              <div>
                <label style={{ display: "block", fontSize: 12, fontWeight: 700, color: "var(--ip-ink)", marginBottom: 4 }}>Description</label>
                <textarea
 rows={3}
 placeholder="Purpose of this bot flow..."
 value={newBotDesc}
 onChange={(e) => setNewBotDesc(e.target.value)}
 style={{ width: "100%", padding: "8px 12px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 13 }}
                />
              </div>
            </div>

            <div style={{ display: "flex", justifyContent: "flex-end", gap: 8, marginTop: 20 }}>
              <button
 type="button"
 onClick={() => setShowCreateBotModal(false)}
 style={{ padding: "8px 16px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", background: "var(--ip-surface)", fontSize: 13, fontWeight: 600, cursor: "pointer" }}
 >
 Cancel
              </button>
              <button
 type="button"
 onClick={handleCreateNewBot}
 style={{ padding: "8px 18px", borderRadius: 6, border: "none", background: "var(--ip-info)", color: "var(--ip-on-primary)", fontSize: 13, fontWeight: 700, cursor: "pointer" }}
 >
 Create Bot Flow 
              </button>
            </div>
          </div>
        </div>
 )}

 {/* ADD LOGIC NODE MODAL */}
 {showAddNodeModal && (
        <div style={{ position: "fixed", inset: 0, background: "rgba(15,23,42,0.6)", backdropFilter: "blur(4px)", zIndex: 1000, display: "flex", alignItems: "center", justifyContent: "center", padding: 20 }}>
          <div style={{ background: "var(--ip-surface)", borderRadius: 16, width: "100%", maxWidth: 500, padding: 24, boxShadow: "0 20px 40px rgba(0,0,0,0.3)" }}>
            <h3 style={{ margin: "0 0 4px 0", fontSize: 18, fontWeight: 800, color: "var(--ip-ink)" }}>
 + Append Logic Node to Flow
            </h3>
            <p style={{ margin: "0 0 16px 0", fontSize: 13, color: "var(--ip-muted)" }}>
 Add an action, qualification question, or AI agent response.
            </p>

            <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
              <div>
                <label style={{ display: "block", fontSize: 12, fontWeight: 700, color: "var(--ip-ink)", marginBottom: 4 }}>Node Type</label>
                <select
 value={newNodeType}
 onChange={(e) => setNewNodeType(e.target.value)}
 style={{ width: "100%", padding: "8px 12px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 13 }}
 >
                  <option value="message"> Text Message</option>
                  <option value="question"> Qualification Question</option>
                  <option value="condition"> Conditional branch</option>
                  <option value="switch"> Multiple branches</option>
                  <option value="ai_agent"> AI Knowledge Agent</option>
                  <option value="booking"> Calendar Slot Booking</option>
                  <option value="handoff"> Team handoff preview</option>
                </select>
              </div>

              <div>
                <label style={{ display: "block", fontSize: 12, fontWeight: 700, color: "var(--ip-ink)", marginBottom: 4 }}>Node Title</label>
                <input
 type="text"
 placeholder="e.g. Pricing Query or Booking Prompt"
 value={newNodeTitle}
 onChange={(e) => setNewNodeTitle(e.target.value)}
 style={{ width: "100%", padding: "8px 12px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 13 }}
                />
              </div>

              <div>
                <label style={{ display: "block", fontSize: 12, fontWeight: 700, color: "var(--ip-ink)", marginBottom: 4 }}>Prompt or Message Content</label>
                <textarea
 rows={3}
 value={newNodeContent}
 onChange={(e) => setNewNodeContent(e.target.value)}
 style={{ width: "100%", padding: "8px 12px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 13 }}
                />
              </div>
            </div>

            <div style={{ display: "flex", justifyContent: "flex-end", gap: 8, marginTop: 20 }}>
              <button
 type="button"
 onClick={() => setShowAddNodeModal(false)}
 style={{ padding: "8px 16px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", background: "var(--ip-surface)", fontSize: 13, fontWeight: 600, cursor: "pointer" }}
 >
 Cancel
              </button>
              <button
 type="button"
 onClick={handleAddNodeToBot}
 style={{ padding: "8px 18px", borderRadius: 6, border: "none", background: "var(--ip-info)", color: "var(--ip-on-primary)", fontSize: 13, fontWeight: 700, cursor: "pointer" }}
 >
 Append Node
              </button>
            </div>
          </div>
        </div>
 )}

 {/* OMNIPRESENT AI CO-BUILDER MODAL */}
      <AICoBuilderModal
 isOpen={showAiModal}
 onClose={() => setShowAiModal(false)}
 targetType={
 activeTab === "whatsapp"
 ? "whatsapp_template"
 : activeTab === "email"
 ? "email_template"
 : "bot_flow"
 }
 industryDefault="Automotive & Fleet Logistics"
 onApply={(res) => {
 handleApplyAiResult(res);
 }}
      />
    </div>
 );
}

export default function StudioPage() {
 return (
    <Suspense fallback={<div style={{ padding: "40px", color: "var(--ip-muted)" }}>Loading OmniFlow Studio...</div>}>
      <StudioContent />
    </Suspense>
 );
}
