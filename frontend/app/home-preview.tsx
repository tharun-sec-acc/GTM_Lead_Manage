"use client";

import { useState } from "react";
import UiIcon, { type IconName } from "../components/ui-icon";
import styles from "./home.module.css";

const views = {
  Overview: {
    icon: "grid",
    title: "Business command center",
    metrics: [["New leads", "128"], ["Open deals", "18"], ["Tasks due", "7"]],
    activity: [
      ["target", "New lead from a Google ad", "Northstar Studio", "New"],
      ["chat", "Demo requested on WhatsApp", "Priya Shah", "Follow up"],
      ["file", "Invoice sent to customer", "Meadow Works", "Sent"],
    ],
    note: ["spark", "AI call briefing", "Talk with Priya about the demo and agree on the next step."],
  },
  Inbox: {
    icon: "inbox",
    title: "Shared inbox",
    metrics: [["Open conversations", "42"], ["Replies to review", "6"], ["Follow-ups today", "5"]],
    activity: [
      ["chat", "Can we book a demo?", "Priya Shah · WhatsApp", "Reply"],
      ["mail", "Re: Pricing and next steps", "Amir Patel · Email", "Interested"],
      ["chat", "Could you share a brochure?", "Sofia Bose · Live chat", "New"],
    ],
    note: ["spark", "Email sorting with AI", "Amir’s reply was marked interested. Review it and choose your next step."],
  },
  Ads: {
    icon: "target",
    title: "Ads & lead forms",
    metrics: [["Campaign drafts", "4"], ["New leads", "28"], ["Form submissions", "19"]],
    activity: [
      ["target", "Product demo campaign", "Google Ads · Campaign and ad copy", "Draft"],
      ["file", "Demo request form", "Website · Name, work email, company", "Published"],
      ["users", "Priya Shah requested a demo", "Northstar Studio · Meta lead form", "New lead"],
    ],
    note: ["spark", "Ad drafting with AI", "Review the suggested headline, audience and form before you use them."],
  },
  Projects: {
    icon: "clipboard",
    title: "Projects & delivery",
    metrics: [["Active projects", "12"], ["Tasks due", "7"], ["Invoices sent", "9"]],
    activity: [
      ["clipboard", "Review the launch checklist", "Northstar Studio · Maya", "Today"],
      ["chat", "Team chat on website handover", "Meadow Works · 3 replies", "Open"],
      ["file", "Project invoice paid", "Cedar House", "Paid"],
    ],
    note: ["checkCircle", "Next deadline", "Maya owns the Northstar Studio launch checklist. The review is due today."],
  },
} as const satisfies Record<string, {
  icon: IconName;
  title: string;
  metrics: readonly (readonly [string, string])[];
  activity: readonly (readonly [IconName, string, string, string])[];
  note: readonly [IconName, string, string];
}>;

type View = keyof typeof views;
const viewNames = Object.keys(views) as View[];

export default function HomePreview() {
  const [selected, setSelected] = useState<View>("Overview");
  const { title, metrics, activity, note } = views[selected];

  return (
    <figure className={styles.preview} id="command-center" aria-label="Interactive product preview">
      <figcaption className={styles.previewBar}>
        <span className={styles.previewLights} aria-hidden="true"><i /><i /><i /></span>
        <span>InsightPilots workspace</span>
        <span className={styles.previewLabel}>Sample data</span>
      </figcaption>
      <div className={styles.previewControls} role="group" aria-label="Preview workspace view">
        {viewNames.map(name => (
          <button
            type="button"
            key={name}
            aria-pressed={name === selected}
            aria-controls="workspace-preview-content"
            onClick={() => setSelected(name)}
          >
            <UiIcon name={views[name].icon} size={15} /> {name}
          </button>
        ))}
      </div>
      <div id="workspace-preview-content" className={styles.previewBody} aria-live="polite">
        <div key={selected} className={styles.previewContent}>
          <h2>{title}</h2>
          <dl className={styles.previewMetrics}>
            {metrics.map(([label, value]) => (
              <div key={label}><dt>{label}</dt><dd>{value}</dd></div>
            ))}
          </dl>
          <div className={styles.activity}>
            <h3>Recent activity</h3>
            <ul>
              {activity.map(([icon, name, source, status]) => (
                <li key={name}>
                  <span className={styles.activityIcon}><UiIcon name={icon} size={16} /></span>
                  <span><strong>{name}</strong><small>{source}</small></span>
                  <span className={styles.activityStatus}>{status}</span>
                </li>
              ))}
            </ul>
          </div>
          <div className={styles.previewNote}>
            <UiIcon name={note[0]} size={18} />
            <p><strong>{note[1]}</strong> {note[2]}</p>
          </div>
        </div>
      </div>
    </figure>
  );
}
