"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useAuth } from "../lib/auth-context";

interface RecentRecord {
  href: string;
  title: string;
}

const RECORDS_UPDATED = "ip:recent-workspace-records";
const RECORD_PATH = /^\/(?:leads|intelligence\/jobs)\/[a-z0-9_%.-]+$/i;

function readRecords(key: string): RecentRecord[] {
  try {
    const stored: unknown = JSON.parse(sessionStorage.getItem(key) ?? "[]");
    return Array.isArray(stored)
      ? stored.filter((item): item is RecentRecord =>
        item && typeof item.href === "string" && RECORD_PATH.test(item.href) &&
        typeof item.title === "string" && item.title.length > 0,
      ).slice(0, 5)
      : [];
  } catch {
    return [];
  }
}

function useRecordKey() {
  const { user, organization } = useAuth();
  return user?.id && organization?.id ? `ip:recent-workspace-records:${user.id}:${organization.id}` : null;
}

export function useRememberRecord() {
  const key = useRecordKey();
  return useCallback(({ href, title }: RecentRecord) => {
    if (!key || !title || !RECORD_PATH.test(href)) return;
    try {
      const records = readRecords(key).filter(record => record.href !== href);
      sessionStorage.setItem(key, JSON.stringify([{ href, title }, ...records].slice(0, 5)));
      window.dispatchEvent(new CustomEvent(RECORDS_UPDATED));
    } catch {
      // Browsing records is still available when session storage is disabled.
    }
  }, [key]);
}

export default function RecentWorkspaceRecords({ onNavigate }: { onNavigate: () => void }) {
  const key = useRecordKey();
  const [state, setState] = useState<{ key: string; records: RecentRecord[] } | null>(null);

  useEffect(() => {
    if (!key) return;
    const refresh = () => setState({ key, records: readRecords(key) });
    refresh();
    window.addEventListener(RECORDS_UPDATED, refresh);
    return () => window.removeEventListener(RECORDS_UPDATED, refresh);
  }, [key]);

  if (!state || state.key !== key || !state.records.length) return null;

  return (
    <details className="sidebar-recent-records">
      <summary>Recent records</summary>
      <ul>
        {state.records.map(({ href, title }) => (
          <li key={href}><Link href={href} onClick={onNavigate}>{title}</Link></li>
        ))}
      </ul>
    </details>
  );
}
