"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import ContactPanel from "./contact-panel";
import ScrollReveals from "./scroll-reveals";
import UiIcon, { type IconName } from "./ui-icon";
import { displayDate, intelligenceRequest as request, label, statusTone, type JobSummary, type Page } from "../lib/intelligence";
import styles from "./workspace-overview.module.css";

interface WorkspaceOverviewProps {
  companies: number;
  domains: number;
  imports: number;
  loaded: boolean;
  showActivity: boolean;
  productName?: string;
  productIndustries?: string[];
}

const areas = [
  {
    title: "Messages & follow-ups",
    icon: "chat",
    tone: "purple",
    links: [
      ["/omnichannel", "Shared inbox & live chat"],
      ["/followups", "Bulk email, reply sorting & reminders"],
      ["/telephony", "Calls & AI assistants"],
    ],
  },
  {
    title: "Ads, forms & chatbots",
    icon: "target",
    tone: "pink",
    links: [
      ["/advertising", "Google & Meta Ads and lead forms"],
      ["/studio", "WhatsApp templates & chatbot builder"],
      ["/automation", "Automatic follow-ups & approvals"],
    ],
  },
  {
    title: "Sales & contacts",
    icon: "users",
    tone: "blue",
    links: [
      ["#companies", "Companies & contacts"],
      ["/crm", "Deals & sales forecasts"],
      ["/deal-rooms", "Deal rooms & shared plans"],
    ],
  },
  {
    title: "Company & market research",
    icon: "globe",
    tone: "green",
    links: [
      ["/prospecting", "Find new leads"],
      ["/intelligence", "Research a company"],
      ["/market-intelligence", "Follow industry news"],
      ["/signals", "See buying signals"],
    ],
  },
  {
    title: "Invoices & projects",
    icon: "file",
    tone: "amber",
    links: [
      ["/commerce", "Quotes, invoices & payments"],
      ["/projects", "Projects, task assignments & team chat"],
      ["/customers", "Customer support & onboarding"],
    ],
  },
  {
    title: "Team & workspace",
    icon: "settings",
    tone: "purple",
    links: [
      ["/settings/organization", "Company workspace settings"],
      ["/settings/team", "Team members & access"],
      ["/meetings", "Bookings & meeting notes"],
      ["/analytics", "Business reports"],
    ],
  },
] as const satisfies readonly {
  title: string;
  icon: IconName;
  tone: string;
  links: readonly (readonly [string, string])[];
}[];

export default function WorkspaceOverview({
  companies,
  domains,
  imports,
  loaded,
  showActivity,
  productName,
  productIndustries = [],
}: WorkspaceOverviewProps) {
  const [research, setResearch] = useState<Page<JobSummary> | null>(null);
  const [campaigns, setCampaigns] = useState<{ status: string }[] | null>(null);
  const [researchError, setResearchError] = useState(false);

  useEffect(() => {
    if (!showActivity) return;

    let active = true;
    void request<Page<JobSummary>>("/intelligence/research?limit=3")
      .then(result => { if (active) setResearch(result); })
      .catch(() => { if (active) setResearchError(true); });

    void request<{ status: string }[]>("/campaigns")
      .then(result => { if (active) setCampaigns(result); })
      .catch(() => { if (active) setCampaigns(null); });

    return () => { active = false; };
  }, [showActivity]);

  const activeCampaigns = campaigns?.filter(campaign => campaign.status === "active").length;
  const markets = productIndustries.slice(0, 3).join(", ");
  const metrics = [
    ["Companies", loaded ? companies : null, "companies"],
    ["Confirmed websites", loaded ? domains : null, "checkCircle"],
    ["Active email campaigns", activeCampaigns, "mail"],
    ["Spreadsheets imported", loaded ? imports : null, "upload"],
  ] as const;

  function openSearch() {
    window.dispatchEvent(new CustomEvent("open-command-palette"));
  }

  return (
    <div className={styles.overview} id="workspace-overview">
      <ScrollReveals rootId="workspace-overview" />
      <div className={styles.hero}>
        <div className={styles.intro}>
          <div>
            <h1>Global business command center</h1>
            <p>
              {productName
                ? <>Manage sales and follow-ups for <strong>{productName}</strong>{markets && <> in {markets}</>}.</>
                : "Manage customer conversations, sales, invoices and projects from one place."}
            </p>
          </div>
          <a className={styles.importLink} href="#import"><UiIcon name="upload" size={16} /> Import companies</a>
        </div>
        <button type="button" className={`secondary ${styles.search}`} onClick={openSearch}>
          <UiIcon name="search" size={20} />
          <span><strong>Search your workspace</strong><small>Find contacts, deals or invoices, or ask InsightPilots AI.</small></span>
          <UiIcon name="arrow" size={17} />
        </button>
        {showActivity && (
          <dl className={styles.metrics}>
            {metrics.map(([title, value, icon]) => (
              <div key={title}>
                <dt><UiIcon name={icon} size={15} /> {title}</dt>
                <dd aria-label={value == null ? "Unavailable" : undefined}>{value ?? "—"}</dd>
              </div>
            ))}
          </dl>
        )}
      </div>

      <div className={styles.tools}>
        <h2>Workspace tools</h2>
        <div className={styles.cards}>
          {areas.map(area => (
            <article data-scroll-reveal="pending" key={area.title} className={styles.card} data-tone={area.tone}>
              <div className={styles.cardTitle}>
                <span><UiIcon name={area.icon} size={19} /></span>
                <h3>{area.title}</h3>
              </div>
              <ul>
                {area.links.map(([href, name]) => (
                  <li key={href}><Link href={href}>{name}<UiIcon name="arrow" size={14} /></Link></li>
                ))}
              </ul>
            </article>
          ))}
        </div>
      </div>

      <ContactPanel compact />

      {showActivity && (
        <details className={`workspace-recent ${styles.research}`}>
          <summary>
            <UiIcon name="spark" size={17} />
            <span>Recent company research</span>
            {research && <span className={styles.researchCount}>{research.total}</span>}
          </summary>
          {researchError && <p role="alert" className="error">Couldn’t load recent research. Try again later.</p>}
          <div className={styles.researchList}>
            {research?.items.map(job => (
              <Link key={job.id} className="activity-row" href={`/intelligence/jobs/${encodeURIComponent(job.id)}`}>
                <span><strong>{job.company_name}</strong><small>{job.domain} · {displayDate(job.created_at)}</small></span>
                <span className={`status-pill ${statusTone(job.status)}`}>{label(job.status)}</span>
              </Link>
            ))}
            {!researchError && !research?.items.length && (
              <p>{research ? "No company research yet." : "Loading recent research…"}</p>
            )}
          </div>
          <Link className="text-link" href="/intelligence">Open company research <UiIcon name="arrow" size={15} /></Link>
        </details>
      )}
    </div>
  );
}
