"use client";

import { useTheme, type Density, type ThemeName } from "../lib/theme";

const THEMES: { value: ThemeName; label: string }[] = [
  { value: "light", label: "Daylight" },
  { value: "dark", label: "After Hours" },
  { value: "system", label: "System" },
];
const DENSITIES: { value: Density; label: string }[] = [
  { value: "comfortable", label: "Cozy" },
  { value: "compact", label: "Compact" },
];

export default function ThemeToggle() {
  const { theme, density, setTheme, setDensity } = useTheme();
  return (
    <div className="appearance-controls">
      <div role="group" aria-label="Theme">
        {THEMES.map(t => <button type="button" key={t.value} aria-pressed={theme === t.value} onClick={() => setTheme(t.value)}>{t.label}</button>)}
      </div>
      <div role="group" aria-label="Density">
        {DENSITIES.map(d => <button type="button" key={d.value} aria-pressed={density === d.value} onClick={() => setDensity(d.value)}>{d.label}</button>)}
      </div>
      <div className="appearance-selects">
        <select aria-label="Theme" value={theme} onChange={event => setTheme(event.target.value as ThemeName)}>
          {THEMES.map(t => <option key={t.value} value={t.value}>{t.label}</option>)}
        </select>
        <select aria-label="Density" value={density} onChange={event => setDensity(event.target.value as Density)}>
          {DENSITIES.map(d => <option key={d.value} value={d.value}>{d.label}</option>)}
        </select>
      </div>
    </div>
  );
}
