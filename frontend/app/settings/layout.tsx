"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import UiIcon, { type IconName } from "../../components/ui-icon";
import styles from "./settings.module.css";

const GROUPS: { label: string; items: { href: string; label: string; icon: IconName }[] }[] = [
  {
    label: "Personal",
    items: [
      { href: "/settings/profile", label: "Profile", icon: "user" },
    ],
  },
  {
    label: "Workspace",
    items: [
      { href: "/settings/organization", label: "Organization", icon: "companies" },
      { href: "/settings/team", label: "Team & Roles", icon: "users" },
      { href: "/settings/privileges", label: "Permissions", icon: "key" },
      { href: "/settings/integrations", label: "Integrations", icon: "plug" },
      { href: "/settings/email-accounts", label: "Email Accounts", icon: "mail" },
      { href: "/settings/billing", label: "Billing", icon: "card" },
      { href: "/settings/health", label: "System Health", icon: "cpu" },
    ],
  },
  {
    label: "Admin",
    items: [
      { href: "/admin/quality", label: "Quality Registry", icon: "checkCircle" },
      { href: "/zoho", label: "Zoho CRM", icon: "link" },
    ],
  },
];

export default function SettingsLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const isActive = (href: string) => pathname === href || pathname.startsWith(href + "/");

  return (
    <div className={styles.settingsLayout}>
      <nav aria-label="Settings sections" className={styles.settingsNav}>
        {GROUPS.map(group => (
          <div key={group.label} className={styles.navGroup}>
            <p className={styles.groupLabel}>{group.label}</p>
            {group.items.map(item => {
              const active = isActive(item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-current={active ? "page" : undefined}
                  className={`${styles.navItem}${active ? ` ${styles.navItemActive}` : ""}`}
                >
                  <span className={styles.navIcon}><UiIcon name={item.icon} size={15} /></span>
                  {item.label}
                </Link>
              );
            })}
          </div>
        ))}
      </nav>
      <div className={styles.settingsContent}>{children}</div>
    </div>
  );
}
