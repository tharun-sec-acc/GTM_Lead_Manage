import UiIcon from "./ui-icon";
import styles from "./contact-panel.module.css";

const phoneNumber = "+918147750910";
const displayPhone = "+91 8147750910";
const callHref = `tel:${phoneNumber}`;
const email = "info@suncrest.cloud";
const demoEmail = `mailto:${email}?subject=${encodeURIComponent("InsightPilots demo request")}`;

const contactOptions = [
  { name: "Call", value: displayPhone, href: callHref, icon: "phone", external: false },
  { name: "WhatsApp", value: displayPhone, href: `https://wa.me/${phoneNumber.slice(1)}`, icon: "chat", external: true },
  { name: "Email", value: email, href: `mailto:${email}`, icon: "mail", external: false },
] as const;

export function FloatingContact() {
  return (
    <nav className={styles.floating} aria-label="Quick contact">
      <a className={styles.floatingAction} href="#contact"><UiIcon name="chat" size={17} /> Talk to us</a>
      <a className={styles.floatingCall} href={callHref} aria-label={`Call ${displayPhone}`}>
        <UiIcon name="phone" size={16} /> {displayPhone}
      </a>
    </nav>
  );
}

export default function ContactPanel({ compact = false }: { compact?: boolean }) {
  return (
    <div className={`${styles.panel}${compact ? ` ${styles.compact}` : ""}`} id="contact" role="region" aria-labelledby="contact-title" data-scroll-reveal="pending" tabIndex={-1}>
      <div className={styles.intro}>
        <h2 id="contact-title">Talk to us</h2>
        <p>{compact ? "Have a question about your workspace?" : "Ask a question or see how InsightPilots could work for your team."}</p>
      </div>
      {!compact && <a className={styles.demo} href={demoEmail}><UiIcon name="calendar" size={18} /> Request a demo <UiIcon name="arrow" size={17} /></a>}
      <ul className={styles.links}>
        {contactOptions.map(({ name, value, href, icon, external }) => (
          <li key={name}>
            <a href={href} target={external ? "_blank" : undefined} rel={external ? "noopener noreferrer" : undefined}>
              <span className={styles.icon} data-channel={name}><UiIcon name={icon} size={17} /></span>
              <span className={styles.label}><strong>{name}</strong><span>{value}</span></span>
              <UiIcon name={external ? "external" : "arrow"} size={16} />
            </a>
          </li>
        ))}
      </ul>
    </div>
  );
}
