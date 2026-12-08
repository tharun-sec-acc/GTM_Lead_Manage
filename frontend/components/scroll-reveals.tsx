"use client";

import { useEffect } from "react";

export default function ScrollReveals({ rootId }: { rootId: string }) {
  useEffect(() => {
    const root = document.getElementById(rootId);
    if (!root || !window.IntersectionObserver || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    const observer = new IntersectionObserver(entries => {
      for (const entry of entries) {
        if (!entry.isIntersecting) continue;
        entry.target.setAttribute("data-scroll-reveal", "entered");
        observer.unobserve(entry.target);
      }
    }, { threshold: .12 });

    root.querySelectorAll('[data-scroll-reveal="pending"]').forEach(element => observer.observe(element));
    return () => observer.disconnect();
  }, [rootId]);

  return null;
}
