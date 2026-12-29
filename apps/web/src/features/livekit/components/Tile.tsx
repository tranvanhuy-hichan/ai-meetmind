"use client";

import { type TrackReferenceOrPlaceholder } from "@livekit/components-react";
import { Track } from "livekit-client";
import { IconPin, IconPinOff } from "@/components/ui/Icons";
import { PersonTile } from "@/features/livekit/components/PersonTile";
import { ScreenTile } from "@/features/livekit/components/ScreenTile";

export function tileKey(track: TrackReferenceOrPlaceholder): string {
  return `${track.participant.identity}:${track.source}`;
}

interface Props {
  track: TrackReferenceOrPlaceholder;
  isPinned?: boolean;
  /** Left out when there is nothing to pin it above. */
  onPin?: () => void;
}

/** One camera or shared screen, with the button that keeps it large. */
export function Tile({ track, isPinned = false, onPin }: Props) {
  const label = isPinned ? "Bỏ ghim" : "Ghim khung hình";
  const pin = onPin && (
    <button type="button" className={`lk-pin ${isPinned ? "on" : ""}`} aria-pressed={isPinned} aria-label={label} title={label} onClick={onPin}>
      {isPinned ? <IconPinOff size={16} /> : <IconPin size={16} />}
    </button>
  );
  if (track.source === Track.Source.ScreenShare) {
    return <ScreenTile track={track}>{pin}</ScreenTile>;
  }
  return <PersonTile track={track}>{pin}</PersonTile>;
}
