"use client";

import Link from "next/link";
import { avatarClass, IconInbox, IconVideo } from "@/components/ui/Icons";
import { MeetingTableSkeleton } from "@/components/ui/Skeleton";
import { dateTime, PLATFORM_LABEL, ROLE_LABEL, STATUS_LABEL } from "@/lib/format";
import type { MeetingSummary } from "@/lib/types";

export const isLive = (m: MeetingSummary) => m.status === "live" || m.status === "bot_joining";

interface Props {
  meetings: MeetingSummary[] | null;
  orgName?: Map<string, string>;
  empty?: string;
  skeletonRows?: number;
}

/** Meetings as rows; the whole row opens the room. Live meetings come first. */
export function MeetingTable({ meetings, orgName, empty = "Chưa có phiên họp nào.", skeletonRows = 4 }: Props) {
  if (meetings === null) {
    return <MeetingTableSkeleton rows={skeletonRows} />;
  }
  if (meetings.length === 0) {
    return <div className="empty"><IconInbox />{empty}</div>;
  }
  const rows = [...meetings.filter(isLive), ...meetings.filter((m) => !isLive(m))];
  return (
    <div>
      {rows.map((m) => <MeetingRow key={m.id} meeting={m} orgName={orgName} />)}
    </div>
  );
}

function MeetingRow({ meeting, orgName }: { meeting: MeetingSummary; orgName?: Map<string, string> }) {
  const live = isLive(meeting);
  const platform = PLATFORM_LABEL[meeting.platform ?? "meet"];
  const org = orgName ? orgName.get(meeting.org_id) ?? "Khách mời" : "";
  return (
    <Link href={`/meetings/${meeting.id}`} className="mt-row">
      <span className={`icon-tile ${avatarClass(meeting.title)}`}><IconVideo /></span>
      <span className="mt-main">
        <b className="mt-title">{meeting.title}</b>
        <span className="muted small truncate" style={{ display: "block" }}>{org ? `${platform} · ${org}` : platform}</span>
      </span>
      <span className="mt-status">
        <span className={`status ${meeting.status}`}>
          {live && <span className="live-dot" />}
          {STATUS_LABEL[meeting.status]}
        </span>
      </span>
      <span className="mt-role"><span className="tag">{ROLE_LABEL[meeting.role]}</span></span>
      <span className="mt-time num">{dateTime(meeting.created_at)}</span>
      <span className={`btn sm ${live ? "primary" : "soft"}`}>{live ? "Vào phòng" : "Mở"}</span>
    </Link>
  );
}

/** Large card for a meeting that is happening now. */
export function LiveMeetingCard({ meeting, org }: { meeting: MeetingSummary; org: string }) {
  const words = meeting.title.trim().split(/\s+/);
  const letters = words.slice(0, 2).map((w) => w[0]).join("").toUpperCase();
  return (
    <Link href={`/meetings/${meeting.id}`} className="live-card">
      <div className={`cover ${avatarClass(meeting.title)}`}>
        {letters}
        <span className="badge on-air"><span className="live-dot" />{STATUS_LABEL[meeting.status]}</span>
        <span className="badge platform">{PLATFORM_LABEL[meeting.platform ?? "meet"]}</span>
      </div>
      <div className="live-card-foot">
        <div className="grow">
          <b className="truncate">{meeting.title}</b>
          <div className="muted small truncate">{org}</div>
        </div>
        <span className="btn sm soft">Vào phòng</span>
      </div>
    </Link>
  );
}
