"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import UiIcon, { type IconName } from "./ui-icon";
import { getApiBase } from "../lib/api-config";

type CategoryMeta = { label: string; icon: IconName };

type NotificationItem = {
  id: string;
  category: string;
  severity: "high" | "normal" | "low";
  title: string;
  body: string;
  link: string;
  entity_type: string;
  entity_id: string;
  created_at: string;
  unread: boolean;
};

type Summary = {
  total_unread: number;
  by_category: Record<string, number>;
  categories: Record<string, CategoryMeta>;
  generated_at: string;
};

const POLL_MS = 30_000;
const FALLBACK_META: Record<string, CategoryMeta> = {
  signals: { label: "New findings", icon: "spark" },
  messages: { label: "Messages", icon: "chat" },
  tasks: { label: "My tasks", icon: "clipboard" },
  projects: { label: "Projects", icon: "briefcase" },
  meetings: { label: "Meetings", icon: "calendar" },
};

function timeAgo(iso: string): string {
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return "";
  const diff = Date.now() - then;
  const mins = Math.floor(diff / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  if (days < 7) return `${days}d ago`;
  return new Date(iso).toLocaleDateString();
}

async function api<T>(path: string, init?: RequestInit): Promise<T | null> {
  try {
    const res = await fetch(`${getApiBase()}/api/notifications${path}`, {
      credentials: "include",
      cache: "no-store",
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
    });
    if (!res.ok) return null;
    return (await res.json()) as T;
  } catch {
    return null;
  }
}

export default function NotificationBell() {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [filter, setFilter] = useState<string | null>(null);
  const rootRef = useRef<HTMLDivElement>(null);

  const refreshSummary = useCallback(async () => {
    const data = await api<Summary>("/summary");
    if (data) setSummary(data);
  }, []);

  const refreshItems = useCallback(async (category: string | null) => {
    setLoading(true);
    const qs = category ? `?category=${encodeURIComponent(category)}&limit=30` : "?limit=30";
    const data = await api<{ items: NotificationItem[] }>(qs);
    if (data) setItems(data.items);
    setLoading(false);
  }, []);

  // Poll the cheap summary endpoint; full feed loads only when opened.
  useEffect(() => {
    refreshSummary();
    const interval = setInterval(refreshSummary, POLL_MS);
    const onFocus = () => refreshSummary();
    window.addEventListener("focus", onFocus);
    return () => {
      clearInterval(interval);
      window.removeEventListener("focus", onFocus);
    };
  }, [refreshSummary]);

  // Close dropdown on outside click / Escape.
  useEffect(() => {
    if (!open) return;
    const onClick = (e: MouseEvent) => {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onClick);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onClick);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const toggle = () => {
    setOpen((prev) => {
      const next = !prev;
      if (next) {
        refreshSummary();
        refreshItems(filter);
      }
      return next;
    });
  };

  const selectFilter = (cat: string | null) => {
    setFilter(cat);
    refreshItems(cat);
  };

  const markAllRead = async () => {
    await api("/read", { method: "POST", body: JSON.stringify({}) });
    setItems((prev) => prev.map((i) => ({ ...i, unread: false })));
    refreshSummary();
  };

  const openItem = async (item: NotificationItem) => {
    if (item.unread) {
      // Cursors are per-category, so opening an item acknowledges that category.
      await api("/read", {
        method: "POST",
        body: JSON.stringify({ categories: [item.category] }),
      });
      setItems((prev) =>
        prev.map((i) => (i.category === item.category ? { ...i, unread: false } : i))
      );
      refreshSummary();
    }
    setOpen(false);
    router.push(item.link);
  };

  const total = summary?.total_unread ?? 0;
  const metaFor = (cat: string): CategoryMeta =>
    summary?.categories?.[cat] ?? FALLBACK_META[cat] ?? { label: cat, icon: "bell" };
  const categoryEntries = Object.entries(summary?.by_category ?? {}).filter(([, n]) => n > 0);

  return (
    <div className="notif-root" ref={rootRef}>
      <button
        type="button"
        className="icon-button notif-bell"
        aria-label={`Notifications${total > 0 ? `, ${total} unread` : ""}`}
        aria-expanded={open}
        aria-haspopup="true"
        onClick={toggle}
        title="Notifications"
      >
        <UiIcon name="bell" size={18} />
        {total > 0 && (
          <span className="notif-badge" aria-hidden="true">
            {total > 99 ? "99+" : total}
          </span>
        )}
      </button>

      {open && (
        <div className="notif-panel" role="dialog" aria-label="Notifications">
          <div className="notif-panel-header">
            <strong>Notifications</strong>
            {total > 0 && (
              <button type="button" className="notif-mark-read" onClick={markAllRead}>
                Mark all read
              </button>
            )}
          </div>

          {categoryEntries.length > 0 && (
            <div className="notif-filters">
              <button
                type="button"
                className={`notif-chip${filter === null ? " active" : ""}`}
                onClick={() => selectFilter(null)}
              >
                All
              </button>
              {categoryEntries.map(([cat, count]) => (
                <button
                  key={cat}
                  type="button"
                  className={`notif-chip${filter === cat ? " active" : ""}`}
                  onClick={() => selectFilter(cat)}
                >
                  {metaFor(cat).label} · {count}
                </button>
              ))}
            </div>
          )}

          <div className="notif-list">
            {loading && items.length === 0 && (
              <div className="notif-empty">Loading…</div>
            )}
            {!loading && items.length === 0 && (
              <div className="notif-empty">You're all caught up.</div>
            )}
            {items.map((item) => {
              const meta = metaFor(item.category);
              return (
                <button
                  key={item.id}
                  type="button"
                  className={`notif-item${item.unread ? " unread" : ""}${item.severity === "high" ? " high" : ""}`}
                  onClick={() => openItem(item)}
                >
                  <span className="notif-item-icon" aria-hidden="true">
                    <UiIcon name={meta.icon} size={15} />
                  </span>
                  <span className="notif-item-body">
                    <span className="notif-item-title">{item.title}</span>
                    <span className="notif-item-meta">
                      {meta.label} · {timeAgo(item.created_at)}
                    </span>
                  </span>
                  {item.unread && <span className="notif-dot" aria-hidden="true" />}
                </button>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
