import type { Metadata } from "next";
import BrandLink from "../components/brand-link";
import ContactPanel, { FloatingContact } from "../components/contact-panel";
import ScrollReveals from "../components/scroll-reveals";
import UiIcon, { type IconName } from "../components/ui-icon";
import HomeActions from "./home-actions";
import ExplorerGeometry from "../components/explorer-geometry";
import HomePreview from "./home-preview";
import HomeFeatureExample from "./home-feature-examples";
import styles from "./home.module.css";

export const metadata: Metadata = {
  title: "InsightPilots | One workspace for sales, marketing and operations",
  description:
    "Manage customer messages, email campaigns, ads, contacts, invoices and projects in one workspace.",
  openGraph: {
    type: "website",
    siteName: "InsightPilots",
    title: "InsightPilots | From first click to paid invoice",
    description:
      "Find new customers, keep conversations organized, and manage invoices and projects with InsightPilots.",
  },
};

const features = [
  {
    id: "outreach",
    icon: "chat",
    tone: "violet",
    title: "Messages & email",
    items: [
      ["Shared inbox & live chat", "Read and reply to customer messages from WhatsApp, Instagram, LinkedIn, email and web chat in one place."],
      ["Bulk email campaigns", "Review personalized emails before sending them from Gmail or Outlook. Keep track of who has unsubscribed."],
      ["Email sorting with AI", "See who’s interested, who wants a meeting and which emails couldn’t be delivered."],
      ["Follow-ups & notifications", "Schedule follow-up emails and see who needs a reply. Get reminders when work is due."],
    ],
  },
  {
    id: "capture",
    icon: "target",
    tone: "pink",
    title: "Ads, forms & chatbots",
    items: [
      ["Google & Meta Ads", "Create campaign drafts and ad copy with AI. See which ads bring in leads that are a good fit for your business."],
      ["Website forms", "Create forms that save each new contact and show which ad brought them in."],
      ["WhatsApp templates", "Write messages you can use again and send them to Meta for approval."],
      ["Chatbot builder", "Decide what your bot asks, how it responds and when it brings in a teammate. Try the conversation before using it."],
    ],
  },
  {
    id: "sales",
    icon: "briefcase",
    tone: "blue",
    title: "Sales & contacts",
    items: [
      ["Contacts & deals", "Keep company and contact details together. See who owns each deal and how far it’s moved."],
      ["Customer profiles", "See contact details, company research and past conversations on one page."],
      ["AI calling assistants", "Start a call with a suggested goal based on the customer’s profile, including contact details and the open deal or overdue invoice."],
      ["Deal rooms & sales forecasts", "Share next steps with buyers, see which deals need attention and estimate upcoming sales."],
    ],
  },
  {
    id: "intelligence",
    icon: "globe",
    tone: "mint",
    title: "Company & market research",
    items: [
      ["Company research", "Find out who makes buying decisions and what’s changing at a company. Check the sources as you go."],
      ["Market research & alerts", "Follow industry news and spot changes that may make a company ready to buy."],
      ["Global business command center", "See how your business is doing and search for contacts, deals, invoices and tasks from one place."],
    ],
  },
  {
    id: "delivery",
    icon: "file",
    tone: "amber",
    title: "Invoicing & project delivery",
    items: [
      ["Quotes, invoices & payments", "Create quotes and tax invoices, and share a payment link with your customer."],
      ["Projects & tasks", "Set deadlines, assign work and see what’s done on a shared project board."],
      ["Team chat on tasks", "Discuss the work, tag teammates and keep updates on the task itself."],
      ["Customer support & renewals", "Help customers get started, track support requests and see what’s up for renewal. Clients can check progress and pay online."],
    ],
  },
  {
    id: "workspace",
    icon: "users",
    tone: "indigo",
    title: "Team & workspace",
    items: [
      ["Company workspaces & access", "Set up workspaces for your organizations, invite teammates and decide who can see or manage each area."],
      ["Automatic next steps", "Set rules for routine work, like assigning a new lead or asking a teammate to approve an action."],
      ["Bookings & meeting notes", "Let customers book a Google Meet or Teams call. Turn meeting notes into tasks with clear owners."],
    ],
  },
] as const satisfies readonly {
  id: string;
  icon: IconName;
  tone: string;
  title: string;
  items: readonly (readonly [string, string])[];
}[];

export default function HomePage() {
  return (
    <div className={styles.page}>
      <header className={styles.header}>
        <div className={styles.shell}>
          <BrandLink />
          <nav className={styles.navigation} aria-label="Main navigation">
            <a href="#command-center">Overview</a>
            <a href="#features">Features</a>
            <a href="#workflow">How it works</a>
            <a href="#contact">Contact</a>
          </nav>
          <div className={styles.headerActions}><HomeActions placement="header" /></div>
        </div>
      </header>

      <main className={styles.main} id="home-content">
        <ScrollReveals rootId="home-content" />
        <section className={styles.hero} aria-labelledby="hero-title">
          <ExplorerGeometry className={styles.heroGeometry} />
          <div className={`${styles.shell} ${styles.heroLayout}`}>
            <div className={styles.heroIntro}>
              <p className={styles.eyebrow}>Sales, marketing &amp; operations</p>
              <h1 id="hero-title">See further. <span>Move smarter.</span></h1>
              <p className={styles.heroCopy}>
                Find new customers, pick up every conversation where it left off, and manage deals,
                invoices and projects in one place.
              </p>
              <div className={styles.heroActions}>
                <HomeActions placement="hero" />
                <a href="#features" className={styles.secondaryButton}>Explore features <UiIcon name="arrow" size={17} /></a>
              </div>
            </div>
            <HomePreview />
          </div>
        </section>

        <div className={styles.integrationBand}>
          <div className={styles.shell}>
            <span>Connect the tools you use</span>
            <ul aria-label="Tools you can connect">
              {["Google Ads", "Meta Ads", "WhatsApp", "Gmail", "Outlook", "Zoho CRM"].map(name => <li key={name}>{name}</li>)}
            </ul>
          </div>
        </div>

        <section id="features" className={styles.features} aria-labelledby="features-title">
          <div className={styles.shell}>
            <div className={styles.sectionIntro} data-scroll-reveal="pending">
              <h2 id="features-title">What your team can do</h2>
              <p className={styles.exampleIntro}>Explore six areas of the workspace below. Each shows an example with sample data.</p>
              <nav className={styles.featureNav} aria-label="Feature groups">
                {features.map(({ id, title }) => <a key={id} href={`#${id}`}>{title}</a>)}
              </nav>
            </div>
            <div className={styles.featureGrid}>
              {features.map(feature => (
                <article data-scroll-reveal="pending" className={styles.featureCard} id={feature.id} key={feature.id} data-tone={feature.tone}>
                  <span className={styles.featureIcon}><UiIcon name={feature.icon} size={22} /></span>
                  <h3>{feature.title}</h3>
                  <HomeFeatureExample feature={feature.id} />
                  <dl>
                    {feature.items.map(([title, description]) => (
                      <div key={title}>
                        <dt>{title}</dt>
                        <dd>{description}</dd>
                      </div>
                    ))}
                  </dl>
                </article>
              ))}
            </div>
          </div>
        </section>

        <section id="workflow" className={styles.workflow} aria-labelledby="workflow-title">
          <div className={styles.shell}>
            <div className={styles.sectionIntro} data-scroll-reveal="pending">
              <p className={styles.eyebrow}>How it works</p>
              <h2 id="workflow-title">What happens after someone clicks your ad?</h2>
            </div>
            <ol className={styles.workflowSteps}>
              <li data-scroll-reveal="pending"><UiIcon name="target" /><h3>Save the enquiry</h3><p>When someone fills out a form, you get their contact details and see which ad they came from.</p></li>
              <li data-scroll-reveal="pending"><UiIcon name="chat" /><h3>Start the conversation</h3><p>Reply from the shared inbox and give a teammate the next follow-up.</p></li>
              <li data-scroll-reveal="pending"><UiIcon name="clipboard" /><h3>Close and deliver</h3><p>Send a quote, generate an invoice and assign the work to your delivery team.</p></li>
            </ol>
          </div>
        </section>

        <section id="about" className={styles.closeSection} aria-labelledby="close-title">
          <div className={`${styles.shell} ${styles.closeGrid}`}>
            <div className={styles.closePanel} data-scroll-reveal="pending">
              <h2 id="close-title">Bring your team into one workspace.</h2>
              <p>Set up your organization, invite your team and connect the tools you already use.</p>
              <HomeActions placement="footer" />
            </div>
            <ContactPanel />
          </div>
        </section>
      </main>

      <footer className={styles.footer}>
        <div className={styles.shell}>
          <BrandLink />
          <span>&copy; {new Date().getFullYear()} InsightPilots</span>
          <nav aria-label="Footer navigation">
            <a href="#features">Features</a>
            <a href="#workflow">How it works</a>
            <a href="#contact">Contact</a>
          </nav>
        </div>
      </footer>
      <FloatingContact />
    </div>
  );
}
