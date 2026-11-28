// The welcome screen's background: an original drawing in the spirit of clarity.com's hero, not a copy.
// Many thin straight lines join two wave-shaped rails. Where the rails cross, the band seems to twist.
// The lines use the cobalt-dark token at low opacity, so the text in front keeps its contrast.
// The band drifts slowly. Under prefers-reduced-motion it does not move (see BACKDROP_CSS).

const W = 1600;
const H = 900;

function ribbon(n: number, y1: number, a1: number, y2: number, a2: number, waves: number, slant: number, phase: number): string {
  const parts: string[] = [];
  for (let i = 0; i <= n; i++) {
    const t = i / n;
    const x = -200 + t * (W + 400);
    const k = 2 * Math.PI * waves * t + phase;
    const top = y1 + a1 * Math.sin(k);
    const bottom = y2 + a2 * Math.sin(k + Math.PI);
    parts.push(`M${x.toFixed(1)} ${top.toFixed(1)}L${(x + slant).toFixed(1)} ${bottom.toFixed(1)}`);
  }
  return parts.join("");
}

// Computed once, when the module loads: the same path on the server and in the browser.
const MAIN = ribbon(150, 210, 150, 470, 190, 1.15, 220, 0.4);
const FAINT = ribbon(120, 640, 90, 860, 110, 0.9, -160, 2.1);

export const BACKDROP_CSS = `
.wb-drift { animation: wb-drift 38s ease-in-out infinite alternate; transform-origin: 50% 50%; }
.wb-drift-slow { animation: wb-drift-slow 52s ease-in-out infinite alternate; transform-origin: 50% 50%; }
@keyframes wb-drift { from { transform: translate3d(-3%, 0, 0) rotate(-1.5deg); } to { transform: translate3d(3%, 2%, 0) rotate(1.5deg); } }
@keyframes wb-drift-slow { from { transform: translate3d(2%, 1%, 0); } to { transform: translate3d(-2%, -1%, 0); } }
@media (prefers-reduced-motion: reduce) { .wb-drift, .wb-drift-slow { animation: none; } }
`;

export function WelcomeBackdrop() {
  return (
    <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
      <style>{BACKDROP_CSS}</style>
      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="xMidYMid slice" className="h-full w-full">
        <g className="wb-drift" stroke="var(--cl-cobalt-dark)" strokeWidth="1" fill="none" opacity="0.62">
          <path d={MAIN} vectorEffect="non-scaling-stroke" />
        </g>
        <g className="wb-drift-slow" stroke="var(--cl-cobalt-dark)" strokeWidth="1" fill="none" opacity="0.34">
          <path d={FAINT} vectorEffect="non-scaling-stroke" />
        </g>
      </svg>
      {/* A soft ivory wash on the left, behind the words, so the lines never compete with the text. */}
      {/* On a phone the words span the full width: a light wash over the whole band. */}
      <div className="absolute inset-0 bg-[color-mix(in_srgb,var(--cl-ivory)_45%,transparent)] md:hidden" />
      <div className="absolute inset-0 bg-[linear-gradient(90deg,var(--cl-ivory)_0%,color-mix(in_srgb,var(--cl-ivory)_55%,transparent)_42%,transparent_68%)]" />
    </div>
  );
}
