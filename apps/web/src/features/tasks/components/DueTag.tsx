import type { Task } from "@/lib/types";

const DAY_MS = 24 * 3600 * 1000;

/** "2026-11-15" is a day, not a moment: read it as local midnight. */
function getDaysLeft(dueOn: string): number {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  return Math.round((new Date(`${dueOn}T00:00:00`).getTime() - today.getTime()) / DAY_MS);
}

function formatDay(dueOn: string): string {
  const [year, month, day] = dueOn.split("-");
  return `${day}/${month}/${year}`;
}

/** When a task is due: red once it is late, plain when the minutes only have words for it. */
export function DueTag({ task }: { task: Task }) {
  if (!task.due_on) {
    return task.due_date ? <span className="due" title={task.due_date}>{task.due_date}</span> : null;
  }
  if (task.is_done) return <span className="due">{formatDay(task.due_on)}</span>;
  const daysLeft = getDaysLeft(task.due_on);
  if (daysLeft < 0) return <span className="due late">Quá hạn {formatDay(task.due_on)}</span>;
  if (daysLeft === 0) return <span className="due soon">Hôm nay</span>;
  if (daysLeft === 1) return <span className="due soon">Ngày mai</span>;
  return <span className="due">{formatDay(task.due_on)}</span>;
}
