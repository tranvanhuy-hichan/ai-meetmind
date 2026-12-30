"use client";

import Link from "next/link";
import { useSpeakingParticipants, useTracks } from "@livekit/components-react";
import { Track } from "livekit-client";
import { IconExternal } from "@/components/ui/Icons";
import { MediaControls } from "@/features/livekit/components/MediaControls";
import { PersonTile } from "@/features/livekit/components/PersonTile";
import { ScreenTile } from "@/features/livekit/components/ScreenTile";

interface Props {
  meetingId: string;
  title: string;
  onError: (message: string) => void;
}

/** A shared screen if there is one, otherwise whoever is talking. */
export function MiniView() {
  const cameras = useTracks([{ source: Track.Source.Camera, withPlaceholder: true }], { onlySubscribed: false });
  const screens = useTracks([Track.Source.ScreenShare], { onlySubscribed: false });
  const speakers = useSpeakingParticipants();
  const talking = speakers.find((participant) => !participant.isLocal);
  const shown = cameras.find((track) => track.participant.identity === talking?.identity)
    ?? cameras.find((track) => !track.participant.isLocal)
    ?? cameras[0];

  if (screens.length > 0) return <ScreenTile track={screens[0]} />;
  return shown ? <PersonTile track={shown} /> : null;
}

/** The corner window inside the page, on any page but that of the meeting. */
export function MiniCall({ meetingId, title, onError }: Props) {
  const back = `/meetings/${meetingId}`;

  return (
    <>
      <div className="mini-head">
        <strong className="truncate">{title}</strong>
        <Link href={back} aria-label="Quay lại phòng họp" title="Quay lại phòng họp"><IconExternal size={16} /></Link>
      </div>
      <div className="mini-view">
        <MiniView />
        <Link href={back} className="mini-open" aria-label="Mở phòng họp" tabIndex={-1} />
      </div>
      <MediaControls onError={onError} compact />
    </>
  );
}
