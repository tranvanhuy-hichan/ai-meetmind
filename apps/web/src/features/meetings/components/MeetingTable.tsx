"use client";

import Link from "next/link";
import { avatarClass, IconInbox, IconVideo } from "@/components/ui/Icons";
import { MeetingTableSkeleton } from "@/components/ui/Skeleton";
import { useJoinFromOrg } from "@/features/meetings/hooks/useJoinFromOrg";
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
      {rows.map((m) => {
        const org = orgName ? orgName.get(m.org_id) ?? "Khách mời" : "";
        if (m.role === null) {
          return <JoinableRow key={m.id} meeting={m} org={org} />;
        }
        return (
          <Link key={m.id} href={`/meetings/${m.id}`} className="mt-row">
            <RowBody meeting={m} org={org} role={ROLE_LABEL[m.role]} />
          </Link>
        );
      })}
    </div>
  );
}

/** A live meeting of the organization that the user is not in yet: a click adds them and opens the room. */
function JoinableRow({ meeting, org }: { meeting: MeetingSummary; org: string }) {
  const { join, isJoining, error } = useJoinFromOrg(meeting.id);
  return (
    <button type="button" className="mt-row" disabled={isJoining} onClick={join}>
      <RowBody meeting={meeting} org={org} role="Trong tổ chức" error={error} />
    </button>
  );
}

function RowBody({ meeting, org, role, error = "" }: { meeting: MeetingSummary; org: string; role: string; error?: string }) {
  const live = isLive(meeting);
  const platform = PLATFORM_LABEL[meeting.platform ?? "meet"];
  return (
    <>
      <span className={`icon-tile ${avatarClass(meeting.title)}`}><IconVideo /></span>
      <span className="mt-main">
        <b className="mt-title">{meeting.title}</b>
        {error
          ? <span className="error small" role="alert" style={{ display: "block" }}>{error}</span>
          : <span className="muted small truncate" style={{ display: "block" }}>{org ? `${platform} · ${org}` : platform}</span>}
      </span>
      <span className="mt-status">
        <span className={`status ${meeting.status}`}>
          {live && <span className="live-dot" />}
          {STATUS_LABEL[meeting.status]}
        </span>
      </span>
      <span className="mt-role"><span className="tag">{role}</span></span>
      <span className="mt-time num">{dateTime(meeting.created_at)}</span>
      <span className={`btn sm ${live ? "primary" : "soft"}`}>{live ? "Vào phòng" : "Mở"}</span>
    </>
  );
}
