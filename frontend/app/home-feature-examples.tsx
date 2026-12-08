import UiIcon, { type IconName } from "../components/ui-icon";
import styles from "./home-feature-examples.module.css";

type FeatureId = "outreach" | "capture" | "sales" | "intelligence" | "delivery" | "workspace";

function ExampleRow({
  icon,
  title,
  detail,
  status,
}: {
  icon: IconName;
  title: string;
  detail: string;
  status?: string;
}) {
  return (
    <li className={styles.row}>
      <span className={styles.rowIcon}><UiIcon name={icon} size={16} /></span>
      <span className={styles.rowText}><strong>{title}</strong><small>{detail}</small></span>
      {status && <span className={styles.status}>{status}</span>}
    </li>
  );
}

const examples = {
  outreach: (
    <>
      <div className={styles.windowTitle}><strong>Shared inbox</strong><span>3 new conversations</span></div>
      <ul className={styles.channelList} aria-label="Message channels">
        {["WhatsApp", "Instagram", "LinkedIn", "Email", "Live chat"].map(channel => <li key={channel}>{channel}</li>)}
      </ul>
      <ul className={styles.rows}>
        <ExampleRow icon="chat" title="Can we book a demo?" detail="Priya Shah · Live chat" status="Reply due" />
        <ExampleRow icon="mail" title="Re: May product update" detail="Bulk email campaign · Gmail" status="Interested" />
      </ul>
      <div className={styles.note}><UiIcon name="bell" size={15} /> Reminder for Maya · Follow up with Priya today</div>
    </>
  ),
  capture: (
    <>
      <div className={styles.windowTitle}><strong>Campaign builder</strong><span>New campaign</span></div>
      <div className={styles.pair}>
        <div><UiIcon name="target" size={17} /><strong>Book a product demo</strong><small>Google &amp; Meta Ads · Draft</small></div>
        <div><UiIcon name="file" size={17} /><strong>Demo request form</strong><small>Name · Work email · Company</small></div>
      </div>
      <ul className={styles.rows}>
        <ExampleRow icon="chat" title="Demo confirmation" detail="WhatsApp message template" status="In review" />
      </ul>
      <div className={styles.flow} aria-label="Example chatbot conversation">
        <span>Greet</span><UiIcon name="arrow" size={13} /><span>Ask what they need</span><UiIcon name="arrow" size={13} /><span>Hand off</span>
      </div>
    </>
  ),
  sales: (
    <>
      <div className={styles.windowTitle}><strong>Customer profile</strong><span>Deal in progress</span></div>
      <ul className={styles.rows}>
        <ExampleRow icon="user" title="Priya Shah" detail="Northstar Studio · Operations lead" />
      </ul>
      <div className={styles.pair}>
        <div><strong>Open deal</strong><small>Product demo · Maya owns this</small></div>
        <div><strong>Last conversation</strong><small>Asked about team pricing</small></div>
      </div>
      <div className={styles.note}><UiIcon name="spark" size={15} /> AI call briefing · Review the demo and discuss team pricing</div>
    </>
  ),
  intelligence: (
    <>
      <div className={styles.windowTitle}><strong>Research brief</strong><span>Northstar Studio</span></div>
      <ul className={styles.rows}>
        <ExampleRow icon="companies" title="Northstar opens a second office" detail="Company research · Company announcement" />
        <ExampleRow icon="globe" title="More studios are expanding their teams" detail="Market research · Industry news" />
      </ul>
      <div className={styles.note}><UiIcon name="grid" size={15} /> See research updates alongside deals and tasks in the command center</div>
    </>
  ),
  delivery: (
    <>
      <div className={styles.windowTitle}><strong>Project &amp; billing</strong><span>Meadow Works</span></div>
      <ul className={styles.rows}>
        <ExampleRow icon="file" title="Invoice INV-1042" detail="Created from the approved quote" status="Sent" />
        <ExampleRow icon="clipboard" title="Review the launch checklist" detail="Assigned to Maya · Due today" status="In progress" />
      </ul>
      <div className={styles.note}><UiIcon name="chat" size={15} /> Team chat · “@Maya I’ve added the client’s feedback.”</div>
    </>
  ),
  workspace: (
    <>
      <div className={styles.windowTitle}><strong>Company workspaces</strong><span>Team settings</span></div>
      <ul className={styles.rows}>
        <ExampleRow icon="companies" title="Northstar Growth" detail="Maya · Workspace admin" status="Current" />
        <ExampleRow icon="companies" title="Meadow Client Services" detail="Amir · Project team" />
        <ExampleRow icon="users" title="Invite a teammate" detail="Choose what they can see and manage" />
      </ul>
      <div className={styles.note}><UiIcon name="calendar" size={15} /> Meeting notes · Assign each next step to a teammate</div>
    </>
  ),
} satisfies Record<FeatureId, React.ReactNode>;

export default function HomeFeatureExample({ feature }: { feature: FeatureId }) {
  return <div className={styles.example}>{examples[feature]}</div>;
}
