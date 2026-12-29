import Link from "next/link";
import { avatarClass, initials } from "@/components/ui/Icons";
import { Skeleton } from "@/components/ui/Skeleton";
import { isLive } from "@/features/meetings/components/MeetingTable";
import { dateTime, PLATFORM_LABEL, STATUS_LABEL } from "@/lib/format";
import type { MeetingSummary } from "@/lib/types";

const CARDS_IN_A_ROW = 4;

interface Props {
  meetings: MeetingSummary[] | null;
  orgName: Map<string, string>;
}

/** Meetings with a coloured cover, to be recognised at a glance. */
export function MeetingCards({ meetings, orgName }: Props) {
  if (meetings === null) {
    return <div className="hm-cards">{Array.from({ length: CARDS_IN_A_ROW }, (_, i) => <Skeleton key={i} height={222} rounded={20} />)}</div>;
  }
  return (
    <div className="hm-cards">
      {meetings.map((meeting) => (
        <MeetingCard key={meeting.id} meeting={meeting} org={orgName.get(meeting.org_id) ?? "Khách mời"} />
      ))}
    </div>
  );
}

function MeetingCard({ meeting, org }: { meeting: MeetingSummary; org: string }) {
  const live = isLive(meeting);
  return (
    <Link href={`/meetings/${meeting.id}`} className="hm-card">
      <div className={`cover ${avatarClass(meeting.title)}`}>
        <span aria-hidden="true">{initials(meeting.title)}</span>
        <span className={`hm-badge ${live ? "live" : ""}`}>{live && <span className="live-dot" />}{STATUS_LABEL[meeting.status]}</span>
        <span className="hm-badge platform">{PLATFORM_LABEL[meeting.platform ?? "meet"]}</span>
      </div>
      <div className="hm-card-foot">
        <div className="grow">
          <b className="truncate">{meeting.title}</b>
          <span className="muted small truncate num">{org} · {dateTime(meeting.started_at ?? meeting.created_at)}</span>
        </div>
        {live && <span className="btn sm primary">Tham gia</span>}
      </div>
    </Link>
  );
}
