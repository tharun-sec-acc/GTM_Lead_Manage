"use client";

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";

export type ThemeName = "light" | "dark" | "system";
export type Density = "comfortable" | "compact";

const THEME_KEY = "ip-theme-v2";
const DENSITY_KEY = "ip-density";

function resolve(theme: ThemeName): "light" | "dark" {
  if (theme !== "system") return theme;
  if (typeof window === "undefined") return "light";
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

function apply(theme: ThemeName, density: Density) {
  const root = document.documentElement;
  root.dataset.theme = resolve(theme);
  root.dataset.themePref = theme;
  root.dataset.density = density;
}

type Ctx = {
  theme: ThemeName;
  density: Density;
  resolved: "light" | "dark";
  setTheme: (t: ThemeName) => void;
  setDensity: (d: Density) => void;
};

const ThemeContext = createContext<Ctx>({
  theme: "light", density: "comfortable", resolved: "light",
  setTheme: () => {}, setDensity: () => {},
});

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setThemeState] = useState<ThemeName>("light");
  const [density, setDensityState] = useState<Density>("comfortable");
  const [resolved, setResolved] = useState<"light" | "dark">("light");

  useEffect(() => {
    const t = (localStorage.getItem(THEME_KEY) as ThemeName) || "light";
    const d = (localStorage.getItem(DENSITY_KEY) as Density) || "comfortable";
    setThemeState(t); setDensityState(d);
    apply(t, d); setResolved(resolve(t));

    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const onChange = () => {
      if ((localStorage.getItem(THEME_KEY) || "system") === "system") {
        apply("system", (localStorage.getItem(DENSITY_KEY) as Density) || "comfortable");
        setResolved(resolve("system"));
      }
    };
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, []);

  const setTheme = useCallback((t: ThemeName) => {
    setThemeState(t); localStorage.setItem(THEME_KEY, t);
    apply(t, density); setResolved(resolve(t));
  }, [density]);

  const setDensity = useCallback((d: Density) => {
    setDensityState(d); localStorage.setItem(DENSITY_KEY, d);
    apply(theme, d);
  }, [theme]);

  return (
    <ThemeContext.Provider value={{ theme, density, resolved, setTheme, setDensity }}>
      {children}
    </ThemeContext.Provider>
  );
}

export function useTheme() { return useContext(ThemeContext); }
