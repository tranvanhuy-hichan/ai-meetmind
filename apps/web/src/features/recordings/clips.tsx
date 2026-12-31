"use client";

import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { IconPause, IconPlay } from "@/components/ui/Icons";
import { api } from "@/lib/api";
import { parseTime } from "@/lib/format";
import type { Recording, Segment } from "@/lib/types";

/* a little before and after, so that no first or last word is cut off */
const LEAD_S = 1;
const TAIL_S = 1;

const Recordings = createContext<Recording[]>([]);

export function RecordingsProvider({ recordings, children }: { recordings: Recording[]; children: ReactNode }) {
  return <Recordings.Provider value={recordings}>{children}</Recordings.Provider>;
}

interface Clip {
  recordingId: string;
  from: number;
  to: number;
}

/** Where a sentence is in the recordings; nothing when it was said while nobody was recording. */
function findClip(segment: Segment, recordings: Recording[]): Clip | null {
  const spokenAt = segment.spoken_at_ms;
  if (!spokenAt) return null;
  for (const recording of recordings) {
    if (recording.status !== "ready") continue;
    const offsetMs = spokenAt - parseTime(recording.started_at).getTime();
    if (offsetMs < 0 || offsetMs >= recording.duration_ms) continue;
    const length = (segment.end_ms - segment.start_ms) / 1000;
    return { recordingId: recording.id, from: Math.max(0, offsetMs / 1000 - LEAD_S), to: offsetMs / 1000 + length + TAIL_S };
  }
  return null;
}

/* one download per recording, however many sentences are played from it */
const files = new Map<string, Promise<string>>();

function fileUrl(recordingId: string): Promise<string> {
  let url = files.get(recordingId);
  if (url === undefined) {
    url = api.fetchRecording(recordingId).then((blob) => URL.createObjectURL(blob));
    url.catch(() => files.delete(recordingId));
    files.set(recordingId, url);
  }
  return url;
}

/** Plays just this sentence. Shown only when there is a recording of it. */
export function ClipButton({ segment, iconOnly = false }: { segment: Segment; iconOnly?: boolean }) {
  const clip = findClip(segment, useContext(Recordings));
  const audio = useRef<HTMLAudioElement | null>(null);
  const [state, setState] = useState<"idle" | "loading" | "playing" | "failed">("idle");

  useEffect(() => () => audio.current?.pause(), []);

  if (clip === null) return null;

  async function toggle() {
    if (state === "playing") {
      audio.current?.pause();
      return;
    }
    if (clip === null) return;
    setState("loading");
    try {
      const element = new Audio(await fileUrl(clip.recordingId));
      element.onpause = () => setState("idle");
      element.ontimeupdate = () => {
        if (element.currentTime >= clip.to) element.pause();
      };
      audio.current = element;
      element.currentTime = clip.from;
      await element.play();
      setState("playing");
    } catch {
      setState("failed");
    }
  }

  let label = state === "playing" ? "Dừng" : "Nghe đoạn này";
  if (state === "failed") label = "Không phát được, thử lại";
  return (
    <button
      type="button"
      className={iconOnly ? "btn sm ghost clip-button icon-only" : "btn sm ghost clip-button"}
      aria-label={label}
      title={label}
      disabled={state === "loading"}
      onClick={toggle}
    >
      {state === "playing" ? <IconPause size={14} /> : <IconPlay size={14} />}
      {!iconOnly && label}
    </button>
  );
}
