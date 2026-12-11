export default function ExplorerGeometry({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 330 180" fill="none" aria-hidden="true" focusable="false">
      <g stroke="currentColor">
        <path d="M5 140h320M42 15v150M82 15v150M122 15v150M162 15v150M202 15v150M242 15v150M282 15v150M5 40h320M5 90h320" opacity=".22" />
        <ellipse cx="212" cy="88" rx="101" ry="44" transform="rotate(-27 212 88)" />
        <ellipse cx="212" cy="88" rx="81" ry="34" transform="rotate(31 212 88)" opacity=".6" />
        <circle cx="212" cy="88" r="63" strokeDasharray="1 5" />
        <path d="M212 16v144M140 88h144M144 132 280 44" opacity=".7" />
      </g>
      <g fill="var(--ip-secondary)">
        <circle cx="212" cy="88" r="4" />
        <circle cx="275" cy="47" r="3" />
        <circle cx="148" cy="128" r="3" />
      </g>
    </svg>
  );
}
