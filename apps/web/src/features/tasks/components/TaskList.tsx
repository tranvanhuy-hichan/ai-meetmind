"use client";

import { useState } from "react";
import Link from "next/link";
import { avatarClass, IconUser, initials } from "@/components/ui/Icons";
import { DueTag } from "@/features/tasks/components/DueTag";
import { api } from "@/lib/api";
import type { ListedTask } from "@/lib/types";

/** Tasks to tick off; each leads to the meeting it comes from. */
export function TaskList({ tasks, onChanged }: { tasks: ListedTask[]; onChanged: () => void }) {
  const [busyId, setBusyId] = useState("");
  const [error, setError] = useState("");

  async function toggle(task: ListedTask) {
    setBusyId(task.id);
    setError("");
    try {
      await api.setTaskDone(task.id, !task.is_done);
      onChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không cập nhật được công việc");
    } finally {
      setBusyId("");
    }
  }

  return (
    <>
      {error && <div className="notice warn" role="alert" style={{ margin: 12 }}>{error}</div>}
      <ul className="tasks">
        {tasks.map((task) => (
          <li key={task.id} className={task.is_done ? "done" : ""}>
            <input
              type="checkbox"
              checked={task.is_done !== (busyId === task.id)}
              disabled={!task.can_update || busyId !== ""}
              title={task.can_update ? undefined : "Chỉ người phụ trách hoặc chủ trì đánh dấu được"}
              aria-label={`Đã xong: ${task.task}`}
              onChange={() => toggle(task)}
            />
            <Link href={`/meetings/${task.meeting_id}`}>
              <span className="grow">
                <b>{task.task}</b>
                <span className="muted small">{task.is_mine ? "Bạn" : task.owner || "Chưa giao"} · {task.meeting_title}</span>
              </span>
              <DueTag task={task} />
              <Owner name={task.owner} />
            </Link>
          </li>
        ))}
      </ul>
    </>
  );
}

function Owner({ name }: { name: string }) {
  if (!name) return <span className="avatar sm nobody" title="Chưa giao"><IconUser size={16} /></span>;
  return <span className={`avatar sm ${avatarClass(name)}`} title={name}>{initials(name)}</span>;
}
