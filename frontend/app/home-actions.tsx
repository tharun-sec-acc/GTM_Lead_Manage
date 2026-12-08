"use client";

import Link from "next/link";
import UiIcon from "../components/ui-icon";
import { useAuth } from "../lib/auth-context";
import styles from "./home.module.css";

export default function HomeActions({ placement }: { placement: "header" | "hero" | "footer" }) {
  const { isAuthenticated } = useAuth();
  const label = isAuthenticated
    ? "Open dashboard"
    : placement === "hero" ? "Create a workspace" : "Get started";

  return (
    <>
      {placement === "header" && !isAuthenticated && (
        <Link href="/login" className={styles.signIn}>Sign in</Link>
      )}
      <Link href={isAuthenticated ? "/dashboard" : "/register"} className={styles.primaryButton}>
        {label}
        {placement !== "header" && <UiIcon name="arrow" size={17} />}
      </Link>
    </>
  );
}
