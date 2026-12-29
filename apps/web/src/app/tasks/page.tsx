"use client";

import { useState } from "react";
import { Shell } from "@/components/layout/Shell";
import { IconInbox } from "@/components/ui/Icons";
import { Pager } from "@/components/ui/Pager";
import { Skeleton } from "@/components/ui/Skeleton";
import { TaskList } from "@/features/tasks/components/TaskList";
import { api, type TaskScope, type TaskState } from "@/lib/api";
import { useRequireUser } from "@/lib/auth";
import { usePolled } from "@/lib/hooks/usePolled";

const PAGE_SIZE = 20;
const SCOPES: { id: TaskScope; label: string }[] = [
  { id: "mine", label: "Của tôi" },
  { id: "all", label: "Tất cả" },
];
const EMPTY_TEXT: Record<TaskState, string> = {
  open: "Không còn việc nào đang làm.",
  done: "Chưa có việc nào được đánh dấu đã xong.",
};

export default function TasksPage() {
  const { user, logout } = useRequireUser();
  const [scope, setScope] = useState<TaskScope>("mine");
  const [state, setState] = useState<TaskState>("open");
  const [page, setPage] = useState(1);
  const { data, error, reload } = usePolled(user ? `${scope}|${state}|${page}` : null, () =>
    api.listTasks({ scope, state, page, page_size: PAGE_SIZE }),
  );

  function pick(nextScope: TaskScope, nextState: TaskState) {
    setScope(nextScope);
    setState(nextState);
    setPage(1);
  }

  return (
    <Shell user={user} onLogout={logout}>
      <div className="topline">
        <div>
          <h1>Công việc</h1>
          <p>{data === null ? "Đang tải…" : `${data.total} việc ${state === "open" ? "đang làm" : "đã xong"}`}</p>
        </div>
      </div>

      <div className="toolbar loose">
        <div className="page-tabs" role="tablist">
          {SCOPES.map((item) => (
            <button key={item.id} role="tab" aria-selected={scope === item.id} className={scope === item.id ? "active" : ""} onClick={() => pick(item.id, state)}>{item.label}</button>
          ))}
        </div>
        <select className="select" aria-label="Trạng thái" value={state} onChange={(e) => pick(scope, e.target.value as TaskState)}>
          <option value="open">Đang làm</option>
          <option value="done">Đã xong</option>
        </select>
      </div>

      {error && <div className="notice warn" role="alert"><span className="grow">{error}</span><button className="btn sm" onClick={reload}>Thử lại</button></div>}
      {!error && data === null && <Skeleton height={320} rounded={20} />}
      {data?.items.length === 0 && <div className="card empty"><IconInbox />{EMPTY_TEXT[state]}</div>}
      {data !== null && data.items.length > 0 && <section className="card" style={{ overflow: "hidden" }}><TaskList tasks={data.items} onChanged={reload} /></section>}
      {data !== null && <Pager page={page} pageSize={PAGE_SIZE} total={data.total} onPage={setPage} />}
    </Shell>
  );
}
