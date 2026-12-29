import Link from "next/link";
import { avatarClass, IconDoc } from "@/components/ui/Icons";
import type { MeetingMinutes } from "@/features/home/hooks/useRecentMinutes";

const MAX_SHOWN = 4;

/** What the last meetings came to. */
export function RecentMinutes({ recent }: { recent: MeetingMinutes[] }) {
  return (
    <div className="hm-minutes">
      {recent.slice(0, MAX_SHOWN).map(({ meeting, minutes }) => (
        <Link key={meeting.id} href={`/meetings/${meeting.id}`} className="hm-minute">
          <span className={`cover ${avatarClass(meeting.title)}`}><IconDoc size={30} /></span>
          <span className="grow">
            <b className="truncate">{meeting.title}</b>
            <span className="hm-summary">{minutes.summary || "Chưa có tóm tắt."}</span>
            <span className="muted small num">{minutes.decisions.length} quyết định · {minutes.action_items.length} công việc</span>
          </span>
          <span className="btn sm soft">Đọc</span>
        </Link>
      ))}
    </div>
  );
}
