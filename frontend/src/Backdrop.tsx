// One period is 640 wide, so sliding by 640 loops without a seam.
const wave = (height: number) =>
  `M0 200${Array.from({ length: 5 }, () => ` q160 ${-height} 320 0 t320 0`).join("")}`;

/** The coordinate plane that Manim draws on, barely there, with two curves passing through. */
export function Backdrop({ quiet }: { quiet: boolean }) {
  return (
    <div className="backdrop" data-quiet={quiet || undefined} aria-hidden="true">
      <svg viewBox="0 0 2560 400" preserveAspectRatio="xMidYMid slice">
        <path d={wave(230)} />
        <path d={wave(-120)} />
      </svg>
    </div>
  );
}
