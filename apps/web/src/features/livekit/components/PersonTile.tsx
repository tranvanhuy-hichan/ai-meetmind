"use client";

import type { ReactNode } from "react";
import {
  isTrackReference,
  useIsMuted,
  useIsSpeaking,
  VideoTrack,
  type TrackReferenceOrPlaceholder,
} from "@livekit/components-react";
import { Track } from "livekit-client";
import { avatarClass, IconMicOff, initials } from "@/components/ui/Icons";

export function PersonTile({ track, children }: { track: TrackReferenceOrPlaceholder; children?: ReactNode }) {
  const { participant } = track;
  const isSpeaking = useIsSpeaking(participant);
  const isMicrophoneOff = useIsMuted({ participant, source: Track.Source.Microphone });
  const isCameraOff = useIsMuted({ participant, source: Track.Source.Camera });
  const name = participant.name || "Khách";
  const showVideo = isTrackReference(track) && !isCameraOff;

  return (
    <div className={`lk-tile ${isSpeaking ? "speaking" : ""}`}>
      {showVideo ? (
        <VideoTrack trackRef={track} className={participant.isLocal ? "mirrored" : ""} />
      ) : (
        <span className={`avatar lg ${avatarClass(name)}`}>{initials(name)}</span>
      )}
      <span className="lk-name">
        {isMicrophoneOff && <IconMicOff size={14} />}
        <span className="truncate">{participant.isLocal ? `${name} (bạn)` : name}</span>
      </span>
      {children}
    </div>
  );
}
