// Step transitions for the presentation frame, as plain global CSS. (CSS modules do not work
// here: next.config.ts runs every .css file through the Tailwind loader as plain CSS.)
// The frame renders MOTION_CSS once in a <style> tag. Each step is its own route, so the
// content mounts fresh and the enter animation plays once per step. Nothing moves when the
// reader asks for reduced motion.

export const motion = {
  enter: "pf-enter",
  enterLate: "pf-enter pf-late",
  enterLater: "pf-enter pf-later",
  fade: "pf-fade",
  bar: "pf-bar",
} as const;

export const MOTION_CSS = `
.pf-enter { animation: pf-enter 560ms cubic-bezier(0.22, 1, 0.36, 1) both; }
.pf-late { animation-delay: 120ms; }
.pf-later { animation-delay: 260ms; }
.pf-fade { animation: pf-fade 400ms ease-out both; }
.pf-bar { transform-origin: left center; animation: pf-bar 640ms cubic-bezier(0.22, 1, 0.36, 1) both; }
@keyframes pf-enter { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: none; } }
@keyframes pf-fade { from { opacity: 0; } to { opacity: 1; } }
@keyframes pf-bar { from { transform: scaleX(var(--pf-from, 0)); } to { transform: scaleX(var(--pf-to, 1)); } }
@media (prefers-reduced-motion: reduce) {
  .pf-enter, .pf-fade, .pf-bar { animation: none; }
  .pf-bar { transform: scaleX(var(--pf-to, 1)); }
}
`;
