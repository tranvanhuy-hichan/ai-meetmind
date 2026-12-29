interface PersonProps {
  /** Middle of the shoulders, at the bottom edge of the tile. */
  x: number;
  y: number;
  scale: number;
  skin: string;
  hair: string;
  shirt: string;
  hasLongHair?: boolean;
}

/** Head and shoulders, cut off by the tile the person sits in. */
function Person({ x, y, scale, skin, hair, shirt, hasLongHair = false }: PersonProps) {
  return (
    <g transform={`translate(${x} ${y}) scale(${scale})`}>
      {hasLongHair && <path d="M-19-46a19 19 0 0138 0v26h-38z" fill={hair} />}
      <path d="M-32 24V2c0-19 12-28 32-28S32-17 32 2v22z" fill={shirt} />
      <path d="M-6-34H6v9a6 6 0 01-12 0z" fill={skin} />
      <path d="M-6-31c4 3 8 3 12 0v3c-4 3-8 3-12 0z" fill={hair} opacity="0.18" />
      <circle cy="-43" r="14" fill={skin} />
      <path d="M-15-43c-1-12 6-18 15-18s16 6 15 18c-4-1-7-4-9-8-5 5-13 8-21 8z" fill={hair} />
    </g>
  );
}

/** What MeetMind does, in one picture: people talk, their words appear, the minutes write themselves. */
export function MeetingArt() {
  return (
    <svg className="hm-art" viewBox="0 0 372 208" fill="none" aria-hidden="true">
      <clipPath id="art-speaker"><rect x="22" y="26" width="156" height="142" rx="12" /></clipPath>
      <clipPath id="art-top"><rect x="186" y="26" width="84" height="67" rx="12" /></clipPath>
      <clipPath id="art-bottom"><rect x="186" y="101" width="84" height="67" rx="12" /></clipPath>

      {/* the room */}
      <rect x="10" y="14" width="272" height="180" rx="20" fill="#2b1d70" />
      <g clipPath="url(#art-speaker)">
        <path d="M22 26h156v142H22z" fill="#7b61ee" />
        <Person x={100} y={156} scale={1.7} skin="#f3c6a5" hair="#2a1a3e" shirt="#fff" hasLongHair />
      </g>
      <rect x="22" y="26" width="156" height="142" rx="12" stroke="#c8f169" strokeWidth="3" />
      <g clipPath="url(#art-top)">
        <path d="M186 26h84v67h-84z" fill="#bfe3e2" />
        <Person x={228} y={93} scale={0.92} skin="#d99f78" hair="#1f1a2e" shirt="#0d7e8d" />
      </g>
      <g clipPath="url(#art-bottom)">
        <path d="M186 101h84v67h-84z" fill="#ffe39a" />
        <Person x={222} y={168} scale={0.92} skin="#f6cfb2" hair="#7a3a1d" shirt="#c9552a" />
      </g>

      {/* the subtitle */}
      <rect x="36" y="138" width="128" height="24" rx="8" fill="#1b1240" />
      <rect x="46" y="147" width="22" height="6" rx="3" fill="#c8f169" />
      <rect x="73" y="147" width="80" height="6" rx="3" fill="#fff" />
      <circle cx="146" cy="181" r="5" fill="#e5484d" />
      <circle cx="128" cy="181" r="5" fill="#6d5ac0" />
      <circle cx="164" cy="181" r="5" fill="#6d5ac0" />

      {/* the minutes */}
      <rect x="254" y="56" width="108" height="142" rx="14" fill="#d9cffb" />
      <rect x="250" y="50" width="108" height="142" rx="14" fill="#fff" />
      <rect x="264" y="66" width="50" height="8" rx="4" fill="#2b1d70" />
      <rect x="264" y="83" width="80" height="5" rx="2.5" fill="#d8d2ec" />
      <rect x="264" y="94" width="66" height="5" rx="2.5" fill="#d8d2ec" />
      {[112, 137, 162].map((y, index) => (
        <g key={y}>
          <rect x="264" y={y} width="16" height="16" rx="5" fill={index < 2 ? "#0e7c49" : "#e9e4f8"} />
          {index < 2 && <path d={`M268 ${y + 8}l3 3 5-6`} stroke="#fff" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />}
          <rect x="287" y={y + 5} width={[54, 42, 50][index]} height="6" rx="3" fill={index < 2 ? "#8c84ab" : "#d8d2ec"} />
        </g>
      ))}
    </svg>
  );
}
