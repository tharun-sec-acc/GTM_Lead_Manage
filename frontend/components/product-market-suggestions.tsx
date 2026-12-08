"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useAuth } from "../lib/auth-context";

type Suggestion = {
  id: string;
  name: string;
  kind: "company" | "competitor" | "relationship" | "signal" | "market_context" | "public_contact" | "location";
  why_relevant: string;
  locations: string[];
  role?: string;
  registry?: { legal_name: string; url: string; registered_city: string | null };
  evidence: { url: string; title: string; quote: string; retrieved_at: string; license_note?: string }[];
};

type Segment = {
  name: string;
  use_case: string;
  buyer_roles: string[];
  markets_to_explore?: string[];
  trigger_to_watch: string;
  what_to_validate: string;
};

type PublishedCount = { count: number; unit: string; geography: string; period: string; quote: string; url: string; title: string };

type Run = {
  id: string;
  status: "queued" | "running" | "completed" | "failed" | "partial" | "cancelled";
  geography: string;
  plan: {
    product_understanding?: string;
    market_unit?: string;
    segments?: Segment[];
    website_source?: { url?: string; excerpt?: string; note?: string };
  };
  results: Record<string, { sources_read: number; suggestions: Suggestion[]; query: string; published_counts?: PublishedCount[] }>;
  source_notes: string[];
  error: string | null;
  created_at: string;
};

const kinds: Record<Suggestion["kind"], string> = {
  company: "Potential buyer",
  competitor: "Competitor or substitute",
  relationship: "Business relationship",
  signal: "Business signal",
  market_context: "Market context",
  public_contact: "Public professional contact",
  location: "Documented business location",
};

async function json<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : `Request failed (${response.status}).`);
  }
  return response.json() as Promise<T>;
}

export default function ProductMarketSuggestions({ productId }: { productId: string }) {
  const { fetchWithAuth } = useAuth();
  const [runs, setRuns] = useState<Run[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [geography, setGeography] = useState("");
  const [website, setWebsite] = useState("");
  const [filter, setFilter] = useState<Suggestion["kind"] | "all">("all");
  const [notice, setNotice] = useState("");
  const [initial, setInitial] = useState(true);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState<Record<string, string>>({});
  const path = `/api/products/${encodeURIComponent(productId)}/market-suggestions`;
  const selected = runs.find(run => run.id === selectedId) ?? runs[0];
  const active = runs.some(run => run.status === "queued" || run.status === "running");

  useEffect(() => {
    const controller = new AbortController();
    fetchWithAuth(path, { signal: controller.signal })
      .then(json<Run[]>)
      .then(setRuns)
      .catch(error => { if (!controller.signal.aborted) setNotice(error.message); })
      .finally(() => { if (!controller.signal.aborted) setInitial(false); });
    return () => controller.abort();
  }, [path, fetchWithAuth]);

  useEffect(() => {
    if (!active) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const data = await json<Run[]>(await fetchWithAuth(path, { signal: controller.signal }));
        if (!controller.signal.aborted) setRuns(data);
      } catch (error) {
        if (!controller.signal.aborted) setNotice(error instanceof Error ? error.message : "Could not refresh research.");
      } finally {
        if (!controller.signal.aborted) timer = setTimeout(poll, 3500);
      }
    }
    timer = setTimeout(poll, 1500);
    return () => { controller.abort(); clearTimeout(timer); };
  }, [active, path, fetchWithAuth]);

  async function action(work: () => Promise<void>) {
    setBusy(true);
    setNotice("");
    try {
      await work();
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Unable to update your market research.");
    } finally {
      setBusy(false);
    }
  }

  function update(run: Run) {
    setRuns(current => [run, ...current.filter(item => item.id !== run.id)]);
    setSelectedId(run.id);
  }

  const companies = new Set(Object.values(selected?.results ?? {}).flatMap(result =>
    result.suggestions.filter(item => item.kind === "company").map(item => item.id)
  )).size;

  return (
    <section className="detail" aria-labelledby="market-suggestions-title">
      <h2 id="market-suggestions-title">Where and whom to sell to</h2>
      <p>Explore customer segments and buyer roles for this product. Review public evidence before adding a company to your workspace.</p>
      <form className="actions" onSubmit={event => {
        event.preventDefault();
        void action(async () => {
          const run = await json<Run>(await fetchWithAuth(path, {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ geography, website: website.trim() || null }),
          }));
          update(run);
        });
      }}>
        <label>
          Market to explore (optional)
          <input minLength={2} maxLength={160} value={geography}
            placeholder="City, region, or country" onChange={event => setGeography(event.target.value)} />
        </label>
        <label>
          Public product website (optional)
          <input type="url" value={website} placeholder="https://"
            onChange={event => setWebsite(event.target.value)} />
        </label>
        <button disabled={initial || busy || active}>Find market suggestions</button>
      </form>
      {notice && <p role="alert">{notice}</p>}
      {initial && <p role="status">Loading market research…</p>}
      {selected && (
        <>
          <div className="actions">
            <label>
              Research run
              <select value={selected.id} onChange={event => setSelectedId(event.target.value)}>
                {runs.map(run => (
                  <option key={run.id} value={run.id}>
                    {run.geography} · {new Date(run.created_at).toLocaleString()}
                  </option>
                ))}
              </select>
            </label>
            <p role="status">{selected.status} · {Object.keys(selected.results).length} segments checked</p>
            {selected.status !== "completed" && (
              <button type="button" className="secondary" disabled={busy}
                onClick={() => void action(async () => {
                  const operation = selected.status === "queued" || selected.status === "running" ? "cancel" : "resume";
                  update(await json<Run>(await fetchWithAuth(`${path}/${selected.id}`, {
                    method: "PATCH", headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ action: operation }),
                  })));
                })}>
                {selected.status === "queued" || selected.status === "running" ? "Cancel research" : "Resume research"}
              </button>
            )}
            {!!selected.plan.segments?.length && (
              <button type="button" className="secondary" onClick={() => {
                const url = URL.createObjectURL(new Blob([JSON.stringify(selected, null, 2)],
                  { type: "application/json" }));
                const link = document.createElement("a");
                link.href = url;
                link.download = `market-research-${selected.id}.json`;
                link.click();
                setTimeout(() => URL.revokeObjectURL(url), 1000);
              }}>Export evidence and suggestions</button>
            )}
          </div>
          {selected.error && <p role="alert">{selected.error}</p>}
          {selected.plan.product_understanding && (
            <>
              <h3>How this product could be used</h3>
              <p>{selected.plan.product_understanding}</p>
              {selected.plan.website_source?.note && <p>{selected.plan.website_source.note}</p>}
              {selected.plan.website_source?.excerpt && selected.plan.website_source.url && (
                <details>
                  <summary>Product website evidence</summary>
                  <blockquote>{selected.plan.website_source.excerpt}</blockquote>
                  <a href={selected.plan.website_source.url} target="_blank" rel="noreferrer">Product website</a>
                </details>
              )}
              <p role="status">{companies} distinct potential buyers with sources in this run.</p>
              {selected.plan.market_unit && <p>Market sizing unit to validate: {selected.plan.market_unit}. Research coverage reflects the pages checked and cannot establish the total market population.</p>}
              <label>
                Show
                <select value={filter} onChange={event => setFilter(event.target.value as typeof filter)}>
                  <option value="all">All observations</option>
                  {Object.entries(kinds).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
                </select>
              </label>
            </>
          )}
          {selected.plan.segments?.map((segment, index) => {
            const result = selected.results[String(index)];
            const shown = result?.suggestions.filter(item => filter === "all" || item.kind === filter) ?? [];
            return (
              <section key={index} className="detail" aria-label={segment.name}>
                <h3>{segment.name}</h3>
                <p><strong>Suggested use case</strong> {segment.use_case}</p>
                <p><strong>Who to speak with</strong> {segment.buyer_roles.join(", ")}</p>
                {!!segment.markets_to_explore?.length && <p><strong>Markets to explore</strong> {segment.markets_to_explore.join(", ")}</p>}
                {segment.trigger_to_watch && <p><strong>What to watch for</strong> {segment.trigger_to_watch}</p>}
                <p><strong>What to verify</strong> {segment.what_to_validate}</p>
                <p>{result ? `${result.sources_read} public pages checked for “${result.query}”.` : "Public-source discovery pending."}</p>
                {result?.published_counts?.map(count => (
                  <blockquote key={`${count.url}:${count.quote}`}>
                    <p><strong>Published count</strong> {count.count.toLocaleString()} {count.unit} · {count.geography} · {count.period}</p>
                    <p>{count.quote}</p>
                    <a href={count.url} target="_blank" rel="noreferrer">{count.title || count.url}</a>
                  </blockquote>
                ))}
                {result && shown.length === 0 && <p>No citable observations for this view in the pages checked.</p>}
                {shown.map(item => (
                  <article className="detail" key={item.id}>
                    <h4>{item.name}</h4>
                    <p>{kinds[item.kind]}{item.locations.length ? ` · ${item.locations.join(", ")}` : ""}{item.role ? ` · ${item.role}` : ""}</p>
                    <p><strong>Why investigate</strong> {item.why_relevant}</p>
                    {item.registry && (
                      <p>Legal identity matched in GLEIF. <a href={item.registry.url} target="_blank" rel="noreferrer">
                        {item.registry.legal_name}{item.registry.registered_city ? ` · ${item.registry.registered_city}` : ""}
                      </a></p>
                    )}
                    {item.evidence.map(evidence => (
                      <blockquote key={`${evidence.url}:${evidence.quote}`}>
                        <p>{evidence.quote}</p>
                        <a href={evidence.url} target="_blank" rel="noreferrer">{evidence.title || evidence.url}</a>
                        <p>Retrieved {new Date(evidence.retrieved_at).toLocaleDateString()}. {evidence.license_note}</p>
                      </blockquote>
                    ))}
                    {item.kind === "company" && (
                      saved[item.id]
                        ? <Link href={`/leads/${saved[item.id]}`}>Open Lead 360</Link>
                        : <button disabled={busy || selected.status === "running"} type="button"
                            onClick={() => void action(async () => {
                              const record = await json<{ lead_id: string }>(await fetchWithAuth(
                                `${path}/${selected.id}/companies/${item.id}/save`, { method: "POST" },
                              ));
                              setSaved(current => ({ ...current, [item.id]: record.lead_id }));
                            })}>Add company to this product</button>
                    )}
                  </article>
                ))}
              </section>
            );
          })}
          {!!selected.source_notes.length && (
            <details>
              <summary>Source limitations</summary>
              <ul>{selected.source_notes.map((note, index) => <li key={index}>{note}</li>)}</ul>
            </details>
          )}
        </>
      )}
    </section>
  );
}
