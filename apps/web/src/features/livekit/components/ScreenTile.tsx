"use client";

import type { ReactNode } from "react";
import { isTrackReference, VideoTrack, type TrackReferenceOrPlaceholder } from "@livekit/components-react";
import { IconScreenShare } from "@/components/ui/Icons";

/** A shared screen. The one who shares it sees a note instead: showing it to them repeats the screen inside itself. */
export function ScreenTile({ track, children }: { track: TrackReferenceOrPlaceholder; children?: ReactNode }) {
  const { participant } = track;
  const name = participant.name || "Khách";

  return (
    <div className="lk-tile screen">
      {participant.isLocal && (
        <span className="lk-sharing">
          <IconScreenShare size={28} />
          Bạn đang chia sẻ màn hình
        </span>
      )}
      {!participant.isLocal && isTrackReference(track) && <VideoTrack trackRef={track} />}
      <span className="lk-name">
        <span className="truncate">{participant.isLocal ? "Màn hình của bạn" : `Màn hình của ${name}`}</span>
      </span>
      {children}
    </div>
  );
}
