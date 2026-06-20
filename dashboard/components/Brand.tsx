/**
 * Brand mark — the agent's "bot" glyph. Theme-aware: surface/border read from
 * CSS variables so it sits correctly on both the light paper and dark onyx
 * canvases, with the rationed indigo accent as its only color.
 */
export function Brand({ size = 22 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 32 32"
      fill="none"
      aria-hidden
      xmlns="http://www.w3.org/2000/svg"
    >
      <rect width="32" height="32" rx="8" fill="var(--surface-2)" />
      <rect
        x="0.5"
        y="0.5"
        width="31"
        height="31"
        rx="7.5"
        stroke="var(--border)"
      />
      <rect
        x="8"
        y="10"
        width="16"
        height="13"
        rx="3.5"
        stroke="var(--accent)"
        strokeWidth="1.8"
      />
      <circle cx="13" cy="16.5" r="1.6" fill="var(--accent)" />
      <circle cx="19" cy="16.5" r="1.6" fill="var(--accent)" />
      <path
        d="M16 6.5V10"
        stroke="var(--accent)"
        strokeWidth="1.8"
        strokeLinecap="round"
      />
      <circle cx="16" cy="6" r="1.6" fill="var(--accent)" />
      <path
        d="M12 20.2h8"
        stroke="var(--border-strong)"
        strokeWidth="1.6"
        strokeLinecap="round"
      />
    </svg>
  );
}
