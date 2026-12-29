"use client";

import type { ReactNode } from "react";
import dynamic from "next/dynamic";
import { ZoomEmbed } from "@/features/meetings/components/ZoomEmbed";
import type { StageTab } from "@/features/meetings/roomView";
import type { MeetingSummary } from "@/lib/types";

// loaded only for LiveKit meetings: the media library is large and needs a browser
const LiveKitStage = dynamic(() => import("@/features/livekit/components/LiveKitStage").then((m) => m.LiveKitStage), {
  ssr: false,
  loading: () => <div className="lk-lobby">Đang tải phòng họp…</div>,
});

interface Props {
  meeting: MeetingSummary;
  userName: string;
  hasVideo: boolean;
  tab: StageTab;
  hiddenOnMobile: boolean;
  documents: ReactNode;
  results: ReactNode;
  recordings: ReactNode;
  minutes: ReactNode;
  captions: ReactNode;
}

/** Whether the call itself can be shown inside the page. Google Meet cannot be embedded. */
export function hasEmbeddedVideo(meeting: MeetingSummary): boolean {
  if (meeting.platform === "livekit") return true;
  return meeting.platform === "zoom" && !!meeting.meet_url;
}

/** Left side of the room: the call (LiveKit or Zoom) and the shared documents, with captions on top. */
export function RoomStage(props: Props) {
  const { meeting, hasVideo, tab } = props;
  const showVideo = tab === "video";
  const classes = ["stage"];
  if (showVideo) classes.push("stage-video");
  if (props.hiddenOnMobile) classes.push("mobile-room-pane-hide");

  return (
    <div className={classes.join(" ")}>
      {hasVideo && (
        // stays mounted while the documents tab is open, so nobody drops out of the meeting
        <section className="video-pane" hidden={!showVideo} aria-label="Cuộc họp">
          {meeting.platform === "zoom" ? (
            <ZoomEmbed meetingId={meeting.id} url={meeting.meet_url ?? ""} />
          ) : (
            <LiveKitStage meetingId={meeting.id} title={meeting.title} userName={props.userName} audioOnly={meeting.audio_only} pushToTalk={meeting.push_to_talk} />
          )}
        </section>
      )}
      <div className="stage-docs" hidden={tab !== "docs"}>{props.documents}</div>
      {/* stays mounted too: edits that are not saved must survive a look at another tab */}
      {props.minutes && <div className="stage-minutes" hidden={tab !== "minutes"}>{props.minutes}</div>}
      {tab === "results" && props.results}
      {tab === "recordings" && props.recordings}
      {props.captions}
    </div>
  );
}
