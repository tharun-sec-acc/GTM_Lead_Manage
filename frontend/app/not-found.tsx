import Link from "next/link";
import UiIcon from "../components/ui-icon";

export default function NotFound() {
  return (
    <main className="ip-recovery" id="workspace-page-not-found">
      <span className="ip-recovery-icon"><UiIcon name="search" size={22} /></span>
      <h1>Page not found</h1>
      <p>Check the address or go to the homepage to find what you’re looking for.</p>
      <div className="ip-recovery-actions">
        <Link href="/">Go to homepage</Link>
        <Link href="/#contact">Talk to us</Link>
      </div>
    </main>
  );
}
