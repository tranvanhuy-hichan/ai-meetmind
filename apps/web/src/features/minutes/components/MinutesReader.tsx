import { avatarClass, initials } from "@/components/ui/Icons";
import { Evidence } from "@/features/minutes/components/Evidence";
import { MinutesSection } from "@/features/minutes/components/MinutesSection";
import { DueTag } from "@/features/tasks/components/DueTag";
import type { ActionItem, Decision, MinutesData, Segment, Task } from "@/lib/types";

interface Props {
  minutes: MinutesData;
  segments: Segment[];
  tasks: Task[];
  onToggleTask: (task: Task) => void;
}

/** The minutes as a document to read, with tasks to tick off. */
export function MinutesReader({ minutes, segments, tasks, onToggleTask }: Props) {
  return (
    <>
      <MinutesSection title="Tóm tắt">
        <p className="mn-summary">{minutes.summary || "Chưa có tóm tắt."}</p>
      </MinutesSection>
      <MinutesSection title="Kết luận và quyết định" count={minutes.decisions.length}>
        <DecisionList items={minutes.decisions} segments={segments} />
      </MinutesSection>
      <MinutesSection title="Công việc được giao" count={minutes.action_items.length}>
        <TaskTable items={minutes.action_items} segments={segments} tasks={tasks} onToggle={onToggleTask} />
      </MinutesSection>
      <MinutesSection title="Nội dung thảo luận">
        <TopicList items={minutes.topics} />
      </MinutesSection>
    </>
  );
}

function DecisionList({ items, segments }: { items: Decision[]; segments: Segment[] }) {
  if (items.length === 0) return <p className="mn-none">Không có quyết định được ghi nhận.</p>;
  return (
    <ol className="mn-decisions">
      {items.map((decision, index) => (
        <li key={index}>
          <span className="mn-number num">{index + 1}</span>
          <div className="grow">
            <p>{decision.text}</p>
            <Evidence segmentId={decision.evidence_segment_id} segments={segments} />
          </div>
        </li>
      ))}
    </ol>
  );
}

interface TaskTableProps {
  items: ActionItem[];
  segments: Segment[];
  tasks: Task[];
  onToggle: (task: Task) => void;
}

function TaskTable({ items, segments, tasks, onToggle }: TaskTableProps) {
  if (items.length === 0) return <p className="mn-none">Không có công việc nào được giao.</p>;
  return (
    <div className="mn-tasks" role="table" aria-label="Công việc được giao">
      <div className="mn-task mn-task-head" role="row">
        <span role="columnheader">Công việc</span>
        <span role="columnheader">Người phụ trách</span>
        <span role="columnheader">Thời hạn</span>
      </div>
      {items.map((item, index) => {
        const task = tasks.find((candidate) => candidate.id === item.id);
        return (
          <div className={`mn-task ${task?.is_done ? "done" : ""}`} role="row" key={index}>
            <div role="cell" className="mn-task-main">
              {task && (
                <input
                  type="checkbox"
                  checked={task.is_done}
                  disabled={!task.can_update}
                  title={task.can_update ? undefined : "Chỉ người phụ trách hoặc chủ trì đánh dấu được"}
                  aria-label={`Đã xong: ${item.task}`}
                  onChange={() => onToggle(task)}
                />
              )}
              <div className="grow">
                <p>{item.task}</p>
                <Evidence segmentId={item.evidence_segment_id} segments={segments} />
              </div>
            </div>
            <div role="cell" className="mn-owner"><Owner name={item.owner} /></div>
            <div role="cell">
              {task && item.due_date ? <DueTag task={task} /> : <span className="mn-none">Chưa đặt hạn</span>}
            </div>
          </div>
        );
      })}
    </div>
  );
}

function Owner({ name }: { name: string }) {
  if (!name) return <span className="mn-none">Chưa giao</span>;
  return <><span className={`avatar sm ${avatarClass(name)}`}>{initials(name)}</span><span>{name}</span></>;
}

function TopicList({ items }: { items: string[] }) {
  if (items.length === 0) return <p className="mn-none">Không ghi nhận chủ đề.</p>;
  return <ul className="mn-topics">{items.map((topic, index) => <li key={index}>{topic}</li>)}</ul>;
}
