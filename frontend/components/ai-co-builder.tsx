"use client";

import React, { useState, useEffect } from "react";
import UiIcon, { IconName } from "./ui-icon";
import { useAuth } from "../lib/auth-context";

export type AICoBuilderTarget =
 | "pipeline_journey"
 | "project_sprint"
 | "bot_flow"
 | "whatsapp_template"
 | "email_template"
 | "ad_campaign";

export interface AICoBuilderResult {
 target_type: string;
 name: string;
 generated_content: any;
 explanation: string;
 preview_markdown: string;
}

export interface AICoBuilderProps {
 isOpen: boolean;
 onClose: () => void;
 targetType: AICoBuilderTarget;
 initialPrompt?: string;
 industryDefault?: string;
 onApply: (result: AICoBuilderResult) => void | Promise<void>;
}

const TARGET_META: Record<
 AICoBuilderTarget,
 {
 title: string;
 subtitle: string;
 icon: IconName;
 color: string;
 samplePrompts: string[];
 placeholder: string;
 }
> = {
 pipeline_journey: {
 title: "AI Pipeline & Sales Journey Architect",
 subtitle: "Design complete multi-stage deal journeys with probabilistic stage gating, SLAs, and triggers.",
 icon: "target",
 color: "from-blue-600 to-indigo-700",
 samplePrompts: [
      "High-Ticket B2B Enterprise SaaS (6 Stages, Strict SLAs)",
      "Automotive Commercial Fleet Telematics Journey",
      "Inbound Marketing to Product Trial Flow",
      "Executive Consulting Advisory & Procurement",
 ],
 placeholder: "e.g. Build an enterprise commercial fleet sales pipeline with 6 stages, win probability gating, and qualification SLAs...",
 },
 project_sprint: {
 title: "AI Agile Project & Sprint Planner",
 subtitle: "Instantly draft project scopes, milestone roadmaps, and prioritized Kanban sprint tasks.",
 icon: "checkCircle",
 color: "from-emerald-600 to-teal-700",
 samplePrompts: [
      "Client Onboarding & Telematics IoT Deployment",
      "Q4 ERP & CRM migration sprint",
      "Custom API Integration & Webhook Pilot",
      "Security Compliance & ISO 27001 Audit Sprint",
 ],
 placeholder: "e.g. Create a 3-phase client implementation sprint with high-priority API integrations and UAT deliverables...",
 },
 bot_flow: {
 title: "AI PulseBot Conversational Architect",
 subtitle: "Build 24/7 intelligent WhatsApp bot workflows with qualification questions, AI agents, and SDR handoff.",
 icon: "bolt",
 color: "from-purple-600 to-pink-700",
 samplePrompts: [
      "24/7 Inbound SDR & Fleet Size Qualification Bot",
      "Commercial Vehicle Quotation & CPQ Assistant",
      "Tier-1 Technical Support & SLA Escalation Bot",
      "Executive Briefing & Meeting Scheduler Bot",
 ],
 placeholder: "e.g. Create a WhatsApp bot that greets inbound leads, asks their fleet size, branches to a CPQ quote or routes to an SDR...",
 },
 ad_campaign: {
 title: "AI Ad Campaign & Lead Form Engine",
 subtitle: "Generate high-converting Google Search ads, Meta Feed copy, and native lead capture questions.",
 icon: "fire",
 color: "from-amber-600 to-orange-700",
 samplePrompts: [
      "Google Ads High-Intent B2B Fleet Search",
      "Meta Ads Lead Gen for Logistics Enterprises",
      "Omnichannel product launch campaign",
      "Commercial EV Fleet Electrification Acquisition",
 ],
 placeholder: "e.g. Create a multi-channel ad campaign targeting fleet directors with Google ad headlines, Meta copy, and B2B form fields...",
 },
 whatsapp_template: {
 title: "AI WhatsApp Template Writer",
 subtitle: "Draft Meta Cloud API-compliant HSM templates with dynamic variables and interactive quick replies.",
 icon: "send",
 color: "from-green-600 to-emerald-700",
 samplePrompts: [
      "Executive Fleet Telematics ROI Alert",
      "Interactive Product Demo Invitation",
      "GST Invoice & Quarterly Dispatch Notification",
      "Post-Webinar Whitepaper & Meeting Booking",
 ],
 placeholder: "e.g. Write a WhatsApp template offering an instant fleet telematics ROI audit with two quick reply buttons...",
 },
 email_template: {
 title: "AI Visual Email Designer",
 subtitle: "Generate responsive multi-block executive email campaigns with high-impact CTAs and dynamic merge tags.",
 icon: "mail",
 color: "from-indigo-600 to-purple-700",
 samplePrompts: [
      "Executive Account Acceleration Brief",
      "Commercial Vehicle CPQ Specification Proposal",
      "CEO-to-CEO Warm Value Introduction",
      "Quarterly Customer Renewal & Benchmark Report",
 ],
 placeholder: "e.g. Generate an executive cold outreach email with header, hero banner, benchmark analysis, and meeting booking CTA...",
 },
};

const INDUSTRIES = [
  "Automotive & Fleet Logistics",
  "B2B SaaS & Tech",
  "Healthcare & Life Sciences",
  "Manufacturing & Industrial Supply",
  "Financial Services & Fintech",
  "Real Estate & Infrastructure",
  "Agency & Professional Services",
];

const TONES = [
  "Executive Professional",
  "Urgent & High-Converting",
  "Consultative & Warm",
  "Technical & Rigorous",
];

export default function AICoBuilderModal({
 isOpen,
 onClose,
 targetType,
 initialPrompt = "",
 industryDefault = "Automotive & Fleet Logistics",
 onApply,
}: AICoBuilderProps) {
 const { fetchWithAuth } = useAuth();
 const meta = TARGET_META[targetType] || TARGET_META.pipeline_journey;

 const [prompt, setPrompt] = useState<string>(initialPrompt);
 const [industry, setIndustry] = useState<string>(industryDefault);
 const [tone, setTone] = useState<string>("Executive Professional");
 const [isGenerating, setIsGenerating] = useState<boolean>(false);
 const [isApplying, setIsApplying] = useState<boolean>(false);
 const [errorMsg, setErrorMsg] = useState<string | null>(null);
 const [result, setResult] = useState<AICoBuilderResult | null>(null);

 useEffect(() => {
 if (isOpen) {
 if (initialPrompt) setPrompt(initialPrompt);
 setErrorMsg(null);
 }
 }, [isOpen, initialPrompt]);

 if (!isOpen) return null;

 const handleGenerate = async (customPrompt?: string) => {
 const textToUse = (customPrompt || prompt).trim();
 if (!textToUse) {
 setErrorMsg("Please enter a prompt or click one of the suggested templates.");
 return;
 }
 setErrorMsg(null);
 setIsGenerating(true);

 try {
 const res = await fetchWithAuth("/api/studio/ai-generate", {
 method: "POST",
 headers: { "Content-Type": "application/json" },
 body: JSON.stringify({
 prompt: textToUse,
 target_type: targetType,
 industry,
 tone,
 }),
 });

 if (!res.ok) {
 const err = await res.json().catch(() => ({}));
 throw new Error(err.detail || "AI Generation failed");
 }

 const data = await res.json();
 setResult(data);
 } catch (err: any) {
 setErrorMsg(err.message || "Failed to generate asset. Please try again.");
 } finally {
 setIsGenerating(false);
 }
 };

 const handleApplyClick = async () => {
 if (!result) return;
 setIsApplying(true);
 try {
 await onApply(result);
 onClose();
 } catch (err: any) {
 setErrorMsg(err.message || "Failed to apply generated structure.");
 } finally {
 setIsApplying(false);
 }
 };

 return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/75 backdrop-blur-sm animate-fade-in">
      <div className="relative w-full max-w-4xl max-h-[92vh] flex flex-col bg-white dark:bg-slate-900 rounded-2xl shadow-2xl border border-slate-200 dark:border-slate-800 overflow-hidden">
 {/* Header */}
        <div className={`p-6 bg-gradient-to-r ${meta.color} text-white flex items-center justify-between`}>
          <div className="flex items-center space-x-3">
            <div className="w-11 h-11 rounded-xl bg-white/15 backdrop-blur-md flex items-center justify-center text-white border border-white/20 shadow-inner">
              <UiIcon name={meta.icon} size={22} />
            </div>
            <div>
              <div className="flex items-center space-x-2">
                <h2 className="text-xl font-bold tracking-tight">{meta.title}</h2>
                <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-white/20 text-white border border-white/30 backdrop-blur-sm">
 Co-pilot
                </span>
              </div>
              <p className="text-xs text-white/80 mt-0.5 max-w-xl">{meta.subtitle}</p>
            </div>
          </div>
          <button
 onClick={onClose}
 className="w-8 h-8 rounded-lg flex items-center justify-center bg-white/10 hover:bg-white/25 text-white transition-colors"
 >
 ✕
          </button>
        </div>

 {/* Content Body */}
        <div className="flex-1 overflow-y-auto p-6 space-y-5">
 {/* Suggested Chips */}
          <div>
            <label className="block text-xs font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wider mb-2">
 Suggested 1-Click Blueprints
            </label>
            <div className="flex flex-wrap gap-2">
 {meta.samplePrompts.map((p, idx) => (
                <button
 key={idx}
 type="button"
 onClick={() => {
 setPrompt(p);
 handleGenerate(p);
 }}
 className="px-3 py-1.5 rounded-lg text-xs font-medium bg-slate-100 hover:bg-indigo-50 text-slate-700 hover:text-indigo-700 dark:bg-slate-800 dark:hover:bg-indigo-950/50 dark:text-slate-300 dark:hover:text-indigo-300 border border-slate-200 dark:border-slate-700 transition-all text-left"
 >
 {p}
                </button>
 ))}
            </div>
          </div>

 {/* Prompt Area & Controls */}
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <label className="block text-xs font-bold text-slate-700 dark:text-slate-300">
 Custom Instruction or Specific Requirements
              </label>
              <span className="text-[11px] text-slate-400">Natural language prompt</span>
            </div>
            <textarea
 rows={3}
 value={prompt}
 onChange={(e) => setPrompt(e.target.value)}
 placeholder={meta.placeholder}
 className="w-full px-4 py-3 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/80 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 font-sans text-slate-800 dark:text-slate-100 placeholder:text-slate-400"
            />

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-slate-500 dark:text-slate-400 mb-1">
 Target Industry Context
                </label>
                <select
 value={industry}
 onChange={(e) => setIndustry(e.target.value)}
 className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-xs font-medium text-slate-700 dark:text-slate-200 focus:outline-none focus:ring-2 focus:ring-indigo-500"
 >
 {INDUSTRIES.map((ind) => (
                    <option key={ind} value={ind}>
 {ind}
                    </option>
 ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-500 dark:text-slate-400 mb-1">
 Tone & Perspective
                </label>
                <select
 value={tone}
 onChange={(e) => setTone(e.target.value)}
 className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-xs font-medium text-slate-700 dark:text-slate-200 focus:outline-none focus:ring-2 focus:ring-indigo-500"
 >
 {TONES.map((t) => (
                    <option key={t} value={t}>
 {t}
                    </option>
 ))}
                </select>
              </div>
            </div>

            <div className="flex items-center justify-between pt-1">
              <div className="text-xs text-slate-500 dark:text-slate-400 flex items-center space-x-1">
                <span> Grounded generation with multi-tenant data isolation</span>
              </div>
              <button
 type="button"
 onClick={() => handleGenerate()}
 disabled={isGenerating || !prompt.trim()}
 className="px-5 py-2.5 rounded-xl text-xs font-bold bg-indigo-600 hover:bg-indigo-700 text-white shadow-md hover:shadow-indigo-500/25 transition-all flex items-center space-x-2 disabled:opacity-50 disabled:cursor-not-allowed"
 >
 {isGenerating ? (
                  <>
                    <svg className="animate-spin h-4 w-4 text-white" viewBox="0 0 24 24">
                      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
                      <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
                    </svg>
                    <span>Synthesizing Architecture...</span>
                  </>
 ) : (
                  <>
                    <span> Generate with AI</span>
                  </>
 )}
              </button>
            </div>
          </div>

 {errorMsg && (
            <div className="p-3.5 rounded-xl bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 text-rose-700 dark:text-rose-300 text-xs flex items-center space-x-2">
              <span className="font-bold">Error:</span>
              <span>{errorMsg}</span>
            </div>
 )}

 {/* Generated Result Preview */}
 {result && (
            <div className="border border-indigo-200 dark:border-indigo-900/60 rounded-xl bg-indigo-50/30 dark:bg-slate-800/60 p-5 space-y-4 animate-fade-in">
              <div className="flex items-center justify-between border-b border-indigo-100 dark:border-slate-700 pb-3">
                <div className="flex items-center space-x-2">
                  <span className="w-2.5 h-2.5 rounded-full bg-emerald-500 animate-pulse" />
                  <h3 className="text-sm font-bold text-slate-800 dark:text-slate-100">
 Generated Blueprint: <span className="text-indigo-600 dark:text-indigo-400">{result.name}</span>
                  </h3>
                </div>
                <span className="text-xs px-2.5 py-0.5 rounded-full bg-indigo-100 dark:bg-indigo-950 text-indigo-700 dark:text-indigo-300 font-semibold border border-indigo-200 dark:border-indigo-800">
 Ready to Load
                </span>
              </div>

 {/* Strategy Explanation */}
              <div className="text-xs text-slate-600 dark:text-slate-300 bg-white dark:bg-slate-900/70 p-3 rounded-lg border border-slate-200 dark:border-slate-800">
                <span className="font-bold text-indigo-600 dark:text-indigo-400 block mb-0.5">Architectural Strategy:</span>
 {result.explanation}
              </div>

 {/* Targeted Visual Previews */}
 {targetType === "pipeline_journey" && result.generated_content?.stages && (
                <div className="space-y-2">
                  <div className="text-xs font-bold text-slate-700 dark:text-slate-300">Stages & Probabilities:</div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-2">
 {result.generated_content.stages.map((stage: any, sIdx: number) => (
                      <div
 key={sIdx}
 className="p-3 bg-white dark:bg-slate-900 rounded-lg border border-slate-200 dark:border-slate-700 flex flex-col justify-between"
 >
                        <div className="flex items-center justify-between mb-1">
                          <span className="text-xs font-bold text-slate-800 dark:text-slate-200">
 {sIdx + 1}. {stage.name}
                          </span>
                          <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-blue-100 dark:bg-blue-950 text-blue-700 dark:text-blue-300">
 {stage.probability}%
                          </span>
                        </div>
                        <div className="text-[11px] text-slate-500 dark:text-slate-400">
 {stage.is_won ? " Won Gated" : stage.is_lost ? " Disqualified" : "Active Stage"}
                        </div>
                      </div>
 ))}
                  </div>
                </div>
 )}

 {targetType === "project_sprint" && (
                <div className="space-y-3">
 {result.generated_content?.initial_milestones && (
                    <div>
                      <div className="text-xs font-bold text-slate-700 dark:text-slate-300 mb-1.5">Milestone Phases:</div>
                      <div className="space-y-1.5">
 {result.generated_content.initial_milestones.map((m: any, mIdx: number) => (
                          <div
 key={mIdx}
 className="p-2.5 bg-white dark:bg-slate-900 rounded-lg border border-slate-200 dark:border-slate-700 text-xs flex items-center justify-between"
 >
                            <span className="font-semibold text-slate-800 dark:text-slate-200">{m.title}</span>
                            <span className="text-slate-500 text-[11px]">{m.description}</span>
                          </div>
 ))}
                      </div>
                    </div>
 )}

 {result.generated_content?.initial_tasks && (
                    <div>
                      <div className="text-xs font-bold text-slate-700 dark:text-slate-300 mb-1.5">Sprint Tasks:</div>
                      <div className="space-y-1">
 {result.generated_content.initial_tasks.map((t: any, tIdx: number) => (
                          <div
 key={tIdx}
 className="p-2 bg-white dark:bg-slate-900 rounded border border-slate-200 dark:border-slate-700 text-xs flex items-center justify-between"
 >
                            <span className="text-slate-700 dark:text-slate-300">{t.title}</span>
                            <span
 className={`text-[10px] px-2 py-0.5 rounded font-bold uppercase ${
 t.priority === "high"
 ? "bg-rose-100 text-rose-700 dark:bg-rose-950 dark:text-rose-300"
 : t.priority === "medium"
 ? "bg-amber-100 text-amber-700 dark:bg-amber-950 dark:text-amber-300"
 : "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300"
 }`}
 >
 {t.priority}
                            </span>
                          </div>
 ))}
                      </div>
                    </div>
 )}
                </div>
 )}

 {targetType === "ad_campaign" && result.generated_content && (
                <div className="space-y-3">
                  <div className="p-3 bg-white dark:bg-slate-900 rounded-lg border border-slate-200 dark:border-slate-700 text-xs space-y-1.5">
                    <span className="font-bold text-amber-600 dark:text-amber-400 block">Google Search Ad Preview:</span>
                    <div className="text-indigo-600 dark:text-indigo-400 font-bold">
 {result.generated_content.google_ads?.headlines?.slice(0, 3).join(" | ")}
                    </div>
                    <div className="text-slate-600 dark:text-slate-400 text-[11px]">
 {result.generated_content.google_ads?.descriptions?.[0]}
                    </div>
                  </div>

                  <div className="p-3 bg-white dark:bg-slate-900 rounded-lg border border-slate-200 dark:border-slate-700 text-xs space-y-1">
                    <span className="font-bold text-blue-600 dark:text-blue-400 block">Meta Sponsored Feed Copy:</span>
                    <p className="text-slate-700 dark:text-slate-300 italic text-[11px]">
                      "{result.generated_content.meta_ads?.primary_texts?.[0]}"
                    </p>
                    <div className="text-[11px] font-semibold text-slate-800 dark:text-slate-200">
 CTA: {result.generated_content.meta_ads?.call_to_action}
                    </div>
                  </div>

                  <div className="p-3 bg-white dark:bg-slate-900 rounded-lg border border-slate-200 dark:border-slate-700 text-xs space-y-1">
                    <span className="font-bold text-emerald-600 dark:text-emerald-400 block">Lead Form Ingestion Fields:</span>
                    <div className="flex flex-wrap gap-1.5 pt-1">
 {result.generated_content.lead_form?.fields?.map((f: string, fIdx: number) => (
                        <span key={fIdx} className="px-2 py-0.5 rounded bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800 text-[10px] font-mono">
 {f}
                        </span>
 ))}
                    </div>
                  </div>
                </div>
 )}

 {/* Bot Flow Preview */}
 {targetType === "bot_flow" && result.generated_content?.nodes && (
                <div className="space-y-2">
                  <div className="text-xs font-bold text-slate-700 dark:text-slate-300">
 Workflow Sequence ({result.generated_content.nodes.length} Nodes):
                  </div>
                  <div className="space-y-1.5">
 {result.generated_content.nodes.map((n: any, nIdx: number) => (
                      <div
 key={nIdx}
 className="p-2.5 bg-white dark:bg-slate-900 rounded-lg border border-slate-200 dark:border-slate-700 flex items-center justify-between text-xs"
 >
                        <div className="flex items-center space-x-2">
                          <span className="w-5 h-5 rounded-full bg-purple-100 dark:bg-purple-950 text-purple-700 dark:text-purple-300 text-[10px] font-bold flex items-center justify-center">
 {nIdx + 1}
                          </span>
                          <span className="font-semibold text-slate-800 dark:text-slate-200">{n.title}</span>
                        </div>
                        <span className="text-[10px] px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 font-mono uppercase">
 {n.type}
                        </span>
                      </div>
 ))}
                  </div>
                </div>
 )}

 {/* WhatsApp or Email Preview */}
 {(targetType === "whatsapp_template" || targetType === "email_template") && (
                <div className="p-3 bg-white dark:bg-slate-900 rounded-lg border border-slate-200 dark:border-slate-700 text-xs">
                  <pre className="whitespace-pre-wrap font-sans text-slate-700 dark:text-slate-300 text-xs">
 {result.preview_markdown}
                  </pre>
                </div>
 )}
            </div>
 )}
        </div>

 {/* Footer Actions */}
        <div className="p-4 bg-slate-50 dark:bg-slate-800/80 border-t border-slate-200 dark:border-slate-800 flex items-center justify-between">
          <button
 type="button"
 onClick={onClose}
 className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700/50 transition-colors"
 >
 Cancel
          </button>

          <div className="flex items-center space-x-2">
 {result && (
              <button
 type="button"
 onClick={() => handleGenerate()}
 disabled={isGenerating}
 className="px-4 py-2 rounded-xl text-xs font-medium bg-slate-200 hover:bg-slate-300 dark:bg-slate-700 dark:hover:bg-slate-600 text-slate-700 dark:text-slate-200 transition-colors"
 >
 Re-Generate
              </button>
 )}

            <button
 type="button"
 onClick={handleApplyClick}
 disabled={!result || isApplying}
 className="px-6 py-2.5 rounded-xl text-xs font-bold bg-emerald-600 hover:bg-emerald-700 text-white shadow-lg hover:shadow-emerald-500/25 transition-all flex items-center space-x-2 disabled:opacity-50 disabled:cursor-not-allowed"
 >
 {isApplying ? (
                <>
                  <svg className="animate-spin h-4 w-4 text-white" viewBox="0 0 24 24">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
                  </svg>
                  <span>Applying to Workspace...</span>
                </>
 ) : (
                <>
                  <span> Apply to Builder & Edit</span>
                </>
 )}
            </button>
          </div>
        </div>
      </div>
    </div>
 );
}
