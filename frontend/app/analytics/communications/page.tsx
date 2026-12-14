"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useAuth } from "../../../lib/auth-context";
import { getApiBase } from "../../../lib/api-config";

const API_BASE = getApiBase();

interface CommsAnalytics {
  period_days: number;
  overview: {
    total_interactions: number;
    messages: number;
    calls: number;
    simulated_calls_excluded: number;
    active_conversations: number;
    unanswered_conversations: number;
    unread_messages: number;
    resolved_conversations: number;
    channel_distribution: Record<string, number>;
  };
  messaging: {
    inbound: number;
    outbound: number;
    delivery_rate: number | null;
    read_rate: number | null;
    failure_count: number;
    avg_first_response_seconds: number | null;
  };
  voice: {
    total_calls: number;
    answered: number;
    missed: number;
    failed: number;
    answer_rate: number | null;
    avg_answered_duration_seconds: number | null;
    total_talk_seconds: number;
    outcomes: Record<string, number>;
    providers: Record<string, number>;
  };
  team: {
    open_tasks: number;
    overdue_tasks: number;
    conversations_handled: number;
    calls_handled: number;
  };
}

function fmtSeconds(s: number | null | undefined): string {
  if (s == null) return "—";
  if (s < 60) return `${Math.round(s)}s`;
  return `${Math.floor(s / 60)}m ${Math.round(s % 60)}s`;
}
function fmtDuration(s: number): string {
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60);
  return h ? `${h}h ${m}m` : `${m}m ${Math.round(s % 60)}s`;
}
function pct(v: number | null | undefined): string {
  return v == null ? "—" : `${Math.round(v * 100)}%`;
}

function Card({ label, value, sub }: { label: string; value: string | number; sub?: string }) {
  return (
    <div className="rounded-xl border border-[var(--ip-border,#e7e0d5)] bg-white p-4">
      <div className="text-xs uppercase tracking-wide text-[var(--ip-muted,#8a8177)]">{label}</div>
      <div className="mt-1 text-2xl font-semibold text-[var(--ip-ink,#1c1917)]">{value}</div>
      {sub && <div className="mt-0.5 text-xs text-[var(--ip-muted,#8a8177)]">{sub}</div>}
    </div>
  );
}

function BarRow({ label, value, max }: { label: string; value: number; max: number }) {
  const w = max > 0 ? Math.round((value / max) * 100) : 0;
  return (
    <div className="flex items-center gap-3 text-sm">
      <div className="w-36 truncate text-[var(--ip-ink,#1c1917)]">{label}</div>
      <div className="h-2 flex-1 rounded bg-[var(--ip-surface,#f5f1ea)]">
        <div className="h-2 rounded bg-[var(--ip-accent,#4f46e5)]" style={{ width: `${w}%` }} />
      </div>
      <div className="w-10 text-right tabular-nums text-[var(--ip-muted,#8a8177)]">{value}</div>
    </div>
  );
}

export default function CommunicationAnalyticsPage() {
  const { token } = useAuth();
  const [days, setDays] = useState(30);
  const [data, setData] = useState<CommsAnalytics | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      setLoading(true);
      try {
        const res = await fetch(`${API_BASE}/api/analytics/communications?days=${days}`, {
          headers: token ? { Authorization: `Bearer ${token}` } : {},
          credentials: "include",
        });
        if (res.ok && !cancelled) setData(await res.json());
      } finally {
        if (!cancelled) setLoading(false);
      }
    };
    void load();
    return () => { cancelled = true; };
  }, [days, token]);

  const o = data?.overview;
  const m = data?.messaging;
  const v = data?.voice;
  const t = data?.team;
  const maxChannel = Math.max(1, ...Object.values(o?.channel_distribution ?? { x: 0 }));
  const maxOutcome = Math.max(1, ...Object.values(v?.outcomes ?? { x: 0 }));
  const maxProvider = Math.max(1, ...Object.values(v?.providers ?? { x: 0 }));

  return (
    <div className="mx-auto max-w-6xl p-6">
      <div className="mb-6 flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold text-[var(--ip-ink,#1c1917)]">
            Communication Analytics
          </h1>
          <p className="text-sm text-[var(--ip-muted,#8a8177)]">
            Omnichannel messaging and voice metrics. Simulated calls are excluded
            from PSTN figures.
          </p>
        </div>
        <div className="flex gap-2">
          {[7, 30, 90].map(d => (
            <button key={d}
              onClick={() => setDays(d)}
              className={`rounded-lg px-3 py-1.5 text-sm ${days === d
                ? "bg-[var(--ip-ink,#1c1917)] text-white"
                : "border border-[var(--ip-border,#e7e0d5)] bg-white"}`}>
              {d}d
            </button>
          ))}
          <Link href="/analytics"
            className="rounded-lg border border-[var(--ip-border,#e7e0d5)] bg-white px-3 py-1.5 text-sm">
            ← Analytics
          </Link>
        </div>
      </div>

      {loading && <div className="text-sm text-[var(--ip-muted,#8a8177)]">Loading…</div>}
      {!loading && !data && (
        <div className="text-sm text-[var(--ip-muted,#8a8177)]">
          No analytics data available.
        </div>
      )}

      {data && (
        <div className="space-y-8">
          <section>
            <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-[var(--ip-muted,#8a8177)]">
              Overview
            </h2>
            <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
              <Card label="Total interactions" value={o?.total_interactions ?? 0} />
              <Card label="Messages" value={o?.messages ?? 0} />
              <Card label="Calls (real)" value={o?.calls ?? 0}
                sub={o?.simulated_calls_excluded ? `${o.simulated_calls_excluded} simulated excluded` : undefined} />
              <Card label="Active conversations" value={o?.active_conversations ?? 0}
                sub={`${o?.unanswered_conversations ?? 0} unanswered · ${o?.unread_messages ?? 0} unread`} />
              <Card label="Resolved" value={o?.resolved_conversations ?? 0} />
            </div>
            <div className="mt-4 rounded-xl border border-[var(--ip-border,#e7e0d5)] bg-white p-4">
              <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-[var(--ip-muted,#8a8177)]">
                Channel distribution
              </div>
              <div className="space-y-2">
                {Object.entries(o?.channel_distribution ?? {}).map(([ch, n]) => (
                  <BarRow key={ch} label={ch} value={n} max={maxChannel} />
                ))}
                {Object.keys(o?.channel_distribution ?? {}).length === 0 && (
                  <div className="text-sm text-[var(--ip-muted,#8a8177)]">No conversations in period.</div>
                )}
              </div>
            </div>
          </section>

          <section>
            <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-[var(--ip-muted,#8a8177)]">
              Messaging
            </h2>
            <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
              <Card label="Inbound" value={m?.inbound ?? 0} />
              <Card label="Outbound" value={m?.outbound ?? 0} />
              <Card label="Delivery rate" value={pct(m?.delivery_rate)} />
              <Card label="Read rate" value={pct(m?.read_rate)} />
              <Card label="Failures" value={m?.failure_count ?? 0} />
              <Card label="Avg first response" value={fmtSeconds(m?.avg_first_response_seconds)} />
            </div>
          </section>

          <section>
            <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-[var(--ip-muted,#8a8177)]">
              Voice
            </h2>
            <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
              <Card label="Total calls" value={v?.total_calls ?? 0} />
              <Card label="Answered" value={v?.answered ?? 0} />
              <Card label="Missed" value={v?.missed ?? 0} />
              <Card label="Failed" value={v?.failed ?? 0} />
              <Card label="Answer rate" value={pct(v?.answer_rate)} />
              <Card label="Avg answered duration" value={fmtSeconds(v?.avg_answered_duration_seconds)} />
              <Card label="Total talk time" value={fmtDuration(v?.total_talk_seconds ?? 0)} />
            </div>
            <div className="mt-4 grid gap-4 md:grid-cols-2">
              <div className="rounded-xl border border-[var(--ip-border,#e7e0d5)] bg-white p-4">
                <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-[var(--ip-muted,#8a8177)]">
                  Outcomes
                </div>
                <div className="space-y-2">
                  {Object.entries(v?.outcomes ?? {}).map(([k, n]) => (
                    <BarRow key={k} label={k} value={n} max={maxOutcome} />
                  ))}
                  {Object.keys(v?.outcomes ?? {}).length === 0 && (
                    <div className="text-sm text-[var(--ip-muted,#8a8177)]">No calls in period.</div>
                  )}
                </div>
              </div>
              <div className="rounded-xl border border-[var(--ip-border,#e7e0d5)] bg-white p-4">
                <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-[var(--ip-muted,#8a8177)]">
                  Providers
                </div>
                <div className="space-y-2">
                  {Object.entries(v?.providers ?? {}).map(([k, n]) => (
                    <BarRow key={k} label={k} value={n} max={maxProvider} />
                  ))}
                  {Object.keys(v?.providers ?? {}).length === 0 && (
                    <div className="text-sm text-[var(--ip-muted,#8a8177)]">No provider data.</div>
                  )}
                </div>
              </div>
            </div>
          </section>

          <section>
            <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-[var(--ip-muted,#8a8177)]">
              Team workload
            </h2>
            <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
              <Card label="Open tasks" value={t?.open_tasks ?? 0} />
              <Card label="Overdue tasks" value={t?.overdue_tasks ?? 0} />
              <Card label="Conversations" value={t?.conversations_handled ?? 0} />
              <Card label="Calls handled" value={t?.calls_handled ?? 0} />
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
