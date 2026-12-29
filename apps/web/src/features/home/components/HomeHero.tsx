"use client";

import { useEffect, useState } from "react";
import { IconBolt, IconPlus, IconVideo } from "@/components/ui/Icons";
import { MeetingArt } from "@/features/home/components/MeetingArt";
import { JoinCodeForm } from "@/features/meetings/components/JoinCodeForm";
import { getMinutesLeft } from "@/features/meetings/meetingState";
import type { Overview, Rooms } from "@/lib/api";
import type { Platform } from "@/lib/types";

const SOON_MINUTES = 60;

function getGreeting(hour: number): string {
  if (hour < 11) return "Chào buổi sáng";
  if (hour < 18) return "Chào buổi chiều";
  return "Chào buổi tối";
}

function getSubtitle(overview: Overview | null, hasNoOrg: boolean): string {
  if (hasNoOrg) return "Tạo tổ chức đầu tiên để bắt đầu họp cùng đồng nghiệp.";
  const liveCount = overview?.live.length ?? 0;
  if (liveCount > 0) return `${liveCount} phiên họp đang diễn ra.`;
  const next = overview?.upcoming[0];
  if (next?.scheduled_at) {
    const minutesLeft = getMinutesLeft(next.scheduled_at);
    if (minutesLeft <= 0) return `“${next.title}” đã đến giờ họp.`;
    if (minutesLeft <= SOON_MINUTES) return `“${next.title}” bắt đầu sau ${minutesLeft} phút.`;
  }
  return "Bắt đầu một cuộc họp, MeetMind sẽ ghi lời nói và soạn biên bản.";
}

interface Props {
  userName: string;
  overview: Overview | null;
  hasNoOrg: boolean;
  isReady: boolean;
  meetRooms: Rooms;
  onCreate: (platform: Platform) => void;
  onCreateOrg: () => void;
}

/** Who you are and every way into a meeting. */
export function HomeHero(props: Props) {
  // the clock of the browser, not of the server that rendered the page
  const [greeting, setGreeting] = useState("Xin chào");
  useEffect(() => setGreeting(getGreeting(new Date().getHours())), []);
  const firstName = props.userName.trim().split(/\s+/).slice(-1)[0];

  return (
    <section className="hm-hero">
      <div className="hm-hello">
        <h1>{greeting}{firstName && <>, <em>{firstName}</em></>}</h1>
        <p>{getSubtitle(props.overview, props.hasNoOrg)}</p>
        <div className="hm-actions">
          <StartButtons {...props} />
          <JoinCodeForm />
        </div>
      </div>
      <MeetingArt />
    </section>
  );
}

function StartButtons({ hasNoOrg, isReady, meetRooms, onCreate, onCreateOrg }: Props) {
  if (hasNoOrg) {
    return <button className="btn primary" onClick={onCreateOrg}><IconPlus />Tạo tổ chức</button>;
  }
  return (
    <>
      {meetRooms.livekit && (
        <button className="btn primary" disabled={!isReady} onClick={() => onCreate("livekit")}><IconBolt />Họp ngay</button>
      )}
      <button className="btn" disabled={!isReady} onClick={() => onCreate("meet")}><IconVideo />Google Meet</button>
      <button className="btn" disabled={!isReady} onClick={() => onCreate("zoom")}><IconVideo />Zoom</button>
    </>
  );
}
