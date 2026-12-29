import Link from "next/link";
import { avatarClass, initials } from "@/components/ui/Icons";
import { Skeleton } from "@/components/ui/Skeleton";
import { getMeetingTime, getStatusLabel } from "@/features/meetings/meetingState";
import { useJoinFromOrg } from "@/features/meetings/hooks/useJoinFromOrg";
import { dateTime, PLATFORM_LABEL, ROLE_LABEL } from "@/lib/format";
import type { MeetingSummary } from "@/lib/types";

interface Props {
  meetings: MeetingSummary[] | null;
  orgName: Map<string, string>;
  /** On a phone the cards slide sideways instead of stacking up. */
  isStrip?: boolean;
  showRole?: boolean;
  skeletonCount?: number;
}

/** Meetings with a coloured cover, to be recognised at a glance; null while they load. */
export function MeetingCards({ meetings, orgName, isStrip = false, showRole = false, skeletonCount = 4 }: Props) {
  return (
    <div className={`mc-grid ${isStrip ? "strip" : ""}`}>
      {meetings === null && Array.from({ length: skeletonCount }, (_, i) => <Skeleton key={i} height={222} rounded={20} />)}
      {meetings?.map((meeting) => {
        const org = orgName.get(meeting.org_id) ?? "Khách mời";
        if (meeting.role === null) {
          return <JoinableCard key={meeting.id} meeting={meeting} org={org} />;
        }
        return (
          <Link key={meeting.id} href={`/meetings/${meeting.id}`} className="mc-card" title={meeting.title}>
            <CardBody meeting={meeting} org={org} role={showRole ? ROLE_LABEL[meeting.role] : ""} />
          </Link>
        );
      })}
    </div>
  );
}

/** A live meeting of the organization that the user is not in yet: a click adds them and opens the room. */
function JoinableCard({ meeting, org }: { meeting: MeetingSummary; org: string }) {
  const { join, isJoining, error } = useJoinFromOrg(meeting.id);
  return (
    <button type="button" className="mc-card" title={meeting.title} disabled={isJoining} onClick={join}>
      <CardBody meeting={meeting} org={org} role="Trong tổ chức" error={error} />
    </button>
  );
}

function CardBody({ meeting, org, role, error = "" }: { meeting: MeetingSummary; org: string; role: string; error?: string }) {
  const live = meeting.is_live;
  return (
    <>
      <span className={`cover ${avatarClass(meeting.title)}`}>
        <span aria-hidden="true">{initials(meeting.title)}</span>
        <span className={`mc-badge ${live ? "live" : ""}`}>{live && <span className="live-dot" />}{getStatusLabel(meeting)}</span>
        <span className="mc-badge platform">{PLATFORM_LABEL[meeting.platform ?? "meet"]}</span>
        {role && <span className="mc-badge role">{role}</span>}
      </span>
      <span className="mc-foot">
        <span className="grow">
          <b className="truncate">{meeting.title}</b>
          {error
            ? <span className="error small" role="alert">{error}</span>
            : <span className="muted small truncate num">{org} · {dateTime(getMeetingTime(meeting))}</span>}
        </span>
        {live && <span className="btn sm primary">Tham gia</span>}
      </span>
      {meeting.match && (
        <span className="mc-match">{meeting.match.kind === "minutes" ? "Biên bản" : meeting.match.speaker}: “{meeting.match.text}”</span>
      )}
    </>
  );
}
