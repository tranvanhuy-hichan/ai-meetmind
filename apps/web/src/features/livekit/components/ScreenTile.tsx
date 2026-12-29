"use client";

import type { ReactNode } from "react";
import { isTrackReference, VideoTrack, type TrackReferenceOrPlaceholder } from "@livekit/components-react";

/** A shared screen, shown to everybody, the one sharing it included. */
export function ScreenTile({ track, children }: { track: TrackReferenceOrPlaceholder; children?: ReactNode }) {
  const { participant } = track;
  const name = participant.name || "Khách";

  return (
    <div className="lk-tile screen">
      {isTrackReference(track) && <VideoTrack trackRef={track} />}
      <span className="lk-name">
        <span className="truncate">{participant.isLocal ? "Màn hình của bạn" : `Màn hình của ${name}`}</span>
      </span>
      {children}
    </div>
  );
}
