"use client";

import { useEffect, useState } from "react";
import { IconBolt, IconPlus, IconVideo } from "@/components/ui/Icons";
import { MeetingArt } from "@/features/home/components/MeetingArt";
import { JoinCodeForm } from "@/features/meetings/components/JoinCodeForm";
import { isLive } from "@/features/meetings/components/MeetingTable";
import type { Rooms } from "@/lib/api";
import type { MeetingSummary, Platform } from "@/lib/types";

function getGreeting(hour: number): string {
  if (hour < 11) return "Chào buổi sáng";
  if (hour < 18) return "Chào buổi chiều";
  return "Chào buổi tối";
}

function getSubtitle(meetings: MeetingSummary[] | null, hasNoOrg: boolean): string {
  if (hasNoOrg) return "Tạo tổ chức đầu tiên để bắt đầu họp cùng đồng nghiệp.";
  const liveCount = (meetings ?? []).filter(isLive).length;
  if (liveCount > 0) return `${liveCount} phiên họp đang diễn ra.`;
  return "Bắt đầu một cuộc họp, MeetMind sẽ ghi lời nói và soạn biên bản.";
}

interface Props {
  userName: string;
  meetings: MeetingSummary[] | null;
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
        <p>{getSubtitle(props.meetings, props.hasNoOrg)}</p>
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
