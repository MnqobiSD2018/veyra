/** The wordmark. V and A share one shape, inverted, so the name opens and closes on the same angle. */
export function Logo({ className = 'h-5' }: { className?: string }) {
  return (
    <svg viewBox="0 0 196 32" className={className} role="img" aria-label="VEYRA" fill="none" stroke="currentColor" strokeWidth="2.3" strokeLinejoin="miter">
      <path d="M2 2l13 27.4L28 2" />
      <path d="M62 3.2H44v25.6h18M44 16h15" />
      <path d="M76 2l12 15.5L100 2M88 17.5V30" />
      <path d="M116 30V3.2h11.5a6.9 6.9 0 0 1 0 13.8H116M127 17l11 13" />
      <path d="M152 30L165 2.6 178 30" />
    </svg>
  );
}

/** The V alone, inverted: used for empty states and image fallbacks. */
export function Mark({ className = 'size-10' }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden fill="none" stroke="currentColor" strokeWidth="1.4">
      <path d="M4 28L16 4l12 24" />
    </svg>
  );
}
