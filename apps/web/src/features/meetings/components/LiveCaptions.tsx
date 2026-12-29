"use client";

import { useEffect, useState } from "react";
import type { Segment } from "@/lib/types";

/** About two short lines; the transcript panel has everything. */
const MAX_WORDS = 18;

export type CaptionUpdate = { segment: Segment; receivedAt: number };

/** Live events only: loading an old transcript must not replay subtitles on the stage. */
export function LiveCaptions({ captions, translations, lang, connected }: {
  captions: CaptionUpdate[];
  translations: Record<string, string>;
  lang: string | null;
  connected: boolean;
}) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    setNow(Date.now());
    const timer = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(timer);
  }, [captions]);
  const recent = connected ? captions.filter((c) => now - c.receivedAt < 8000 && c.segment.text.trim()) : [];
  const visible = recent.slice(-1); // one sentence at a time, so the video stays in sight
  if (!visible.length) return null;
  return (
    <div className="live-captions" role="region" aria-label="Phụ đề trực tiếp trên màn hình">
      {visible.map(({ segment: s }) => {
        const translated = lang && s.lang !== lang ? translations[s.id] : null;
        // Read the latest words immediately while a translation is still being generated.
        const text = translated || s.text;
        const words = text.split(/\s+/);
        const shown = words.length > MAX_WORDS ? `… ${words.slice(-MAX_WORDS).join(" ")}` : text;
        return (
          <div className={`live-caption ${s.is_final ? "final" : "interim"}`} key={s.id}>
            <span className="live-caption-speaker">{s.speaker}</span>
            <span className="live-caption-text">{shown}</span>
          </div>
        );
      })}
    </div>
  );
}
