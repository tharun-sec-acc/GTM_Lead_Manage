"use client";

import { use, useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { getApiBase } from "../../../lib/api-config";

type Preview = { organization_name: string; recipient_name: string };
type Entry = { speaker: "You" | "Demo assistant"; text: string };

export default function WebCallPublicPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [error, setError] = useState(false);
  const [active, setActive] = useState(false);
  const [message, setMessage] = useState("");
  const [entries, setEntries] = useState<Entry[]>([]);

  useEffect(() => {
    const controller = new AbortController();
    setPreview(null);
    setError(false);
    setActive(false);
    setEntries([]);
    setMessage("");
    fetch(`${getApiBase()}/telephony/webcall/${encodeURIComponent(id)}/session`, {
      cache: "no-store",
      signal: controller.signal,
    })
      .then((response) => {
        if (!response.ok) throw new Error("Preview unavailable.");
        return response.json() as Promise<Preview>;
      })
      .then(setPreview)
      .catch(() => {
        if (!controller.signal.aborted) setError(true);
      });
    return () => controller.abort();
  }, [id]);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = message.trim();
    if (!text) return;
    setEntries((current) => [
      ...current,
      { speaker: "You", text },
      { speaker: "Demo assistant", text: "This preview uses sample replies. Contact the team that shared the link to continue the conversation." },
    ]);
    setMessage("");
  }

  return (
    <main style={{ maxWidth: 560, padding: "48px 20px", margin: "0 auto" }}>
      {error ? (
        <section className="detail">
          <h1>Preview unavailable</h1>
          <p>This link may have expired.</p>
          <Link href="/">Return home</Link>
        </section>
      ) : !preview ? (
        <p role="status">Loading preview…</p>
      ) : (
        <section className="detail">
          <h1>{preview.organization_name}</h1>
          <p>WebCall text demo for {preview.recipient_name}. The demo uses scripted messages and leaves your microphone off.</p>
          {active ? (
            <>
              <div role="log" aria-label="Demo conversation">
                {entries.map((entry, index) => (
                  <p key={index}><strong>{entry.speaker}</strong> {entry.text}</p>
                ))}
              </div>
              <form onSubmit={submit} className="actions">
                <input aria-label="Demo message" value={message} maxLength={500}
                  onChange={(event) => setMessage(event.target.value)} />
                <button type="submit" disabled={!message.trim()}>Send demo message</button>
                <button type="button" onClick={() => setActive(false)}>End demo</button>
              </form>
            </>
          ) : (
            <button type="button" onClick={() => {
              setMessage("");
              setEntries([{ speaker: "Demo assistant", text: "Try typing a sample question." }]);
              setActive(true);
            }}>Start text demo</button>
          )}
        </section>
      )}
    </main>
  );
}
