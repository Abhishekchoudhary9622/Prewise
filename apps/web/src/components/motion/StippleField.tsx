/**
 * Minimal halftone stipple constellation echoing Parsewave's technical aesthetic.
 * Pure lightweight inline SVG (zero JS loop, aria-hidden, respects prefers-reduced-motion).
 */
export function StippleField({ className }: { className?: string }) {
  const dots: { x: number; y: number; r: number; lime?: boolean; delay: string }[] = [
    { x: 14, y: 12, r: 1.4, delay: "0s" },
    { x: 34, y: 10, r: 1.1, delay: "0.6s" },
    { x: 54, y: 14, r: 1.8, lime: true, delay: "1.1s" },
    { x: 74, y: 11, r: 1.0, delay: "1.8s" },
    { x: 94, y: 15, r: 1.3, delay: "0.4s" },
    { x: 114, y: 12, r: 1.0, delay: "2.2s" },
    { x: 24, y: 28, r: 1.1, delay: "0.9s" },
    { x: 44, y: 30, r: 1.5, delay: "1.5s" },
    { x: 64, y: 27, r: 1.2, delay: "0.2s" },
    { x: 84, y: 31, r: 1.9, lime: true, delay: "1.9s" },
    { x: 104, y: 28, r: 1.1, delay: "0.7s" },
    { x: 14, y: 45, r: 1.0, delay: "1.3s" },
    { x: 34, y: 47, r: 1.7, lime: true, delay: "0.5s" },
    { x: 54, y: 44, r: 1.2, delay: "2.0s" },
    { x: 74, y: 46, r: 1.0, delay: "1.0s" },
    { x: 94, y: 44, r: 1.4, delay: "0.3s" },
    { x: 114, y: 47, r: 1.1, delay: "1.7s" },
  ];

  return (
    <svg
      aria-hidden="true"
      width="128"
      height="58"
      viewBox="0 0 128 58"
      className={className}
    >
      {dots.map((d, i) => (
        <circle
          key={i}
          cx={d.x}
          cy={d.y}
          r={d.r}
          fill={d.lime ? "#B6F23A" : "currentColor"}
          style={{
            animation: `stipple-breathe ${d.lime ? "3.4s" : "5.2s"} ease-in-out ${d.delay} infinite`,
          }}
        />
      ))}
    </svg>
  );
}
