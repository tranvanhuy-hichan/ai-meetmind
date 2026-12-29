import Link from "next/link";
import { avatarClass, IconUser, initials } from "@/components/ui/Icons";
import { Skeleton } from "@/components/ui/Skeleton";
import type { MeetingMinutes } from "@/features/home/hooks/useRecentMinutes";
import type { ActionItem, MeetingSummary } from "@/lib/types";

const MAX_TASKS = 6;

interface HomeTask {
  item: ActionItem;
  meeting: MeetingSummary;
  isMine: boolean;
}

/** The minutes hold only the name of an owner, so that is all there is to compare. */
function isSamePerson(owner: string, userName: string): boolean {
  return owner.trim() !== "" && owner.trim().toLowerCase() === userName.trim().toLowerCase();
}

function getTasks(recent: MeetingMinutes[], userName: string): HomeTask[] {
  const tasks: HomeTask[] = [];
  for (const { meeting, minutes } of recent) {
    for (const item of minutes.action_items) {
      tasks.push({ item, meeting, isMine: isSamePerson(item.owner, userName) });
    }
  }
  const mine = tasks.filter((task) => task.isMine);
  const others = tasks.filter((task) => !task.isMine);
  return [...mine, ...others].slice(0, MAX_TASKS);
}

/** Tasks handed out in the latest meetings, those of the reader first. */
export function TaskList({ recent, userName }: { recent: MeetingMinutes[] | null; userName: string }) {
  if (recent === null) return <div className="hm-tasks"><Skeleton height={220} rounded={14} style={{ margin: 16 }} /></div>;
  const tasks = getTasks(recent, userName);
  if (tasks.length === 0) return <p className="hm-blank">Chưa có công việc nào được giao.</p>;
  return (
    <ul className="hm-tasks">
      {tasks.map(({ item, meeting, isMine }, index) => (
        <li key={`${meeting.id}-${index}`}>
          <Link href={`/meetings/${meeting.id}`}>
            {item.owner ? (
              <span className={`avatar sm ${avatarClass(item.owner)}`} title={item.owner}>{initials(item.owner)}</span>
            ) : (
              <span className="avatar sm hm-nobody" title="Chưa giao"><IconUser size={16} /></span>
            )}
            <span className="grow">
              <b>{item.task}</b>
              <span className="muted small">{isMine ? "Bạn" : item.owner || "Chưa giao"} · {meeting.title}</span>
            </span>
            {item.due_date && <span className="mn-due">{item.due_date}</span>}
          </Link>
        </li>
      ))}
    </ul>
  );
}
