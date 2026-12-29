import { clock, dateTime, parseTime, PLATFORM_LABEL } from "@/lib/format";
import type { MeetingSummary, Participant } from "@/lib/types";

function getDuration(meeting: MeetingSummary): string {
  if (!meeting.started_at || !meeting.ended_at) return "—";
  return clock(parseTime(meeting.ended_at).getTime() - parseTime(meeting.started_at).getTime());
}

/** Top of the document: which meeting this was, when, and who took part. */
export function MinutesHeader({ meeting, participants }: { meeting: MeetingSummary; participants: Participant[] }) {
  const names = participants.map((person) => person.name).join(", ");
  return (
    <header className="mn-header">
      <h1>{meeting.title}</h1>
      <dl className="mn-facts">
        <div><dt>Thời gian</dt><dd className="num">{dateTime(meeting.started_at ?? meeting.created_at)}</dd></div>
        <div><dt>Thời lượng</dt><dd className="num">{getDuration(meeting)}</dd></div>
        <div><dt>Hình thức</dt><dd>{PLATFORM_LABEL[meeting.platform ?? "meet"]}</dd></div>
        <div className="mn-people"><dt>Thành phần ({participants.length})</dt><dd>{names}</dd></div>
      </dl>
    </header>
  );
}
