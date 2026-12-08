"use client";

import Link from "next/link";
import UiIcon from "../components/ui-icon";

export default function ErrorPage({ reset }: { reset: () => void }) {
  return (
    <main className="ip-recovery">
      <span className="ip-recovery-icon"><UiIcon name="alert" size={22} /></span>
      <h1>This page couldn’t load</h1>
      <p>Try again, return to the homepage, or get in touch if the problem continues.</p>
      <div className="ip-recovery-actions">
        <button type="button" onClick={reset}>Try again</button>
        <Link href="/">Go to homepage</Link>
        <Link href="/#contact">Talk to us</Link>
      </div>
    </main>
  );
}
