// 20px line icons, drawn here so no icon package ships for a dozen of them.
const PATHS = {
  send: "M10 16V4M5 9l5-5 5 5",
  play: "M7 4.5v11l8.5-5.5z",
  pause: "M7 5v10M13 5v10",
  download: "M10 3.5v9M6 9l4 4 4-4M4 16.5h12",
  share: "M8.3 11.7l3.4-3.4M9 6.2l1.6-1.6a3.4 3.4 0 0 1 4.8 4.8L13.8 11M6.2 9l-1.6 1.6a3.4 3.4 0 0 0 4.8 4.8L11 13.8",
  check: "M4.5 10.5l3.5 3.5 7.5-8",
  script: "M7 6l-4 4 4 4M13 6l4 4-4 4",
  compose: "M9 4H5.5A1.5 1.5 0 0 0 4 5.5v9A1.5 1.5 0 0 0 5.5 16h9a1.5 1.5 0 0 0 1.5-1.5V11M8 12l.4-2.2L15 3.2 16.8 5l-6.6 6.6z",
  sun: "M10 6.8a3.2 3.2 0 1 0 0 6.4 3.2 3.2 0 0 0 0-6.4zM10 2.5v1.2M10 16.3v1.2M2.5 10h1.2M16.3 10h1.2M4.7 4.7l.8.8M14.5 14.5l.8.8M4.7 15.3l.8-.8M14.5 5.5l.8-.8",
  moon: "M16 11.6A6.5 6.5 0 0 1 8.4 4a6.5 6.5 0 1 0 7.6 7.6z",
};

export function Icon({ name }: { name: keyof typeof PATHS }) {
  return (
    <svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true" className={`icon icon-${name}`}>
      <path d={PATHS[name]} />
    </svg>
  );
}

export function GitHub() {
  return (
    <svg viewBox="0 0 16 16" width="18" height="18" aria-hidden="true" fill="currentColor">
      <path d="M8 .2a8 8 0 0 0-2.5 15.6c.4 0 .5-.2.5-.4v-1.4c-2.2.5-2.7-1-2.7-1-.4-1-.9-1.2-.9-1.2-.7-.5.1-.5.1-.5.8 0 1.2.8 1.2.8.7 1.3 1.9.9 2.3.7.1-.5.3-.9.5-1.1-1.8-.2-3.6-.9-3.6-4 0-.8.3-1.6.8-2.1-.1-.2-.4-1 .1-2.1 0 0 .7-.2 2.2.8a7.6 7.6 0 0 1 4 0c1.5-1 2.2-.8 2.2-.8.4 1.1.1 1.9.1 2.1.5.6.8 1.3.8 2.1 0 3.1-1.9 3.7-3.7 3.9.3.3.6.8.6 1.5v2.2c0 .2.1.5.6.4A8 8 0 0 0 8 .2z" />
    </svg>
  );
}
