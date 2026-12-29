"use client";

import type { CSSProperties } from "react";
import {
  isTrackReference,
  useIsMuted,
  useIsSpeaking,
  useTracks,
  VideoTrack,
  type TrackReferenceOrPlaceholder,
} from "@livekit/components-react";
import { Track } from "livekit-client";
import { avatarClass, IconMicOff, initials } from "@/components/ui/Icons";

/** Everybody in the room; a shared screen takes the large area and people move to a strip. */
export function VideoGrid() {
  const cameras = useTracks([{ source: Track.Source.Camera, withPlaceholder: true }], { onlySubscribed: false });
  const screens = useTracks([Track.Source.ScreenShare], { onlySubscribed: false });
  const columns = Math.ceil(Math.sqrt(cameras.length));

  if (screens.length > 0) {
    return (
      <div className="lk-focus">
        <div className="lk-screen"><VideoTrack trackRef={screens[0]} /></div>
        <div className="lk-strip">{cameras.map((track) => <PersonTile key={track.participant.identity} track={track} />)}</div>
      </div>
    );
  }
  return (
    <div className="lk-grid" style={{ "--columns": columns } as CSSProperties}>
      {cameras.map((track) => <PersonTile key={track.participant.identity} track={track} />)}
    </div>
  );
}

export function PersonTile({ track }: { track: TrackReferenceOrPlaceholder }) {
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
    </div>
  );
}
