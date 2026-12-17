import type { Metadata, Viewport } from "next";
import "./style.css";
import "./brand-theme.css";
import "./theme.css";
import AppShell from "../components/app-shell";
import { AuthProvider } from "../lib/auth-context";
import { ThemeProvider } from "../lib/theme";
import { TelemetryProvider } from "../lib/observability/rum";
import ConsentBanner from "../components/ConsentBanner";
import AnalyticsTracker from "../components/AnalyticsTracker";

export const metadata: Metadata = {
  title: "InsightPilots | Enterprise Sales Intelligence Platform",
  description: "Evidence-grounded sales prospecting and autonomous automotive intelligence",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#F7F5F0" },
    { media: "(prefers-color-scheme: dark)", color: "#141619" },
  ],
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" data-scroll-behavior="smooth" suppressHydrationWarning>
      <head>
        <script
          dangerouslySetInnerHTML={{
            __html: `(function(){try{var t=localStorage.getItem('ip-theme-v2')||'light';var d=localStorage.getItem('ip-density')||'comfortable';var r=t==='system'?(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'):t;var e=document.documentElement;e.dataset.theme=r;e.dataset.themePref=t;e.dataset.density=d;}catch(x){}})();`,
          }}
        />
      </head>
      <body>
        <ThemeProvider>
          <AuthProvider>
            <TelemetryProvider />
            <AppShell>{children}</AppShell>
            <ConsentBanner />
            <AnalyticsTracker />
          </AuthProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
