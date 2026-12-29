import type { ReactNode } from "react";
import { IconPlus, IconTrash } from "@/components/ui/Icons";
import { MinutesSection } from "@/features/minutes/components/MinutesSection";
import type { ActionItem, MinutesData } from "@/lib/types";

const PEOPLE_LIST_ID = "minutes-people";

interface Props {
  minutes: MinutesData;
  /** Suggested as owners of a task. */
  names: string[];
  onEdit: (patch: Partial<MinutesData>) => void;
}

function replaceAt<T>(items: T[], index: number, item: T): T[] {
  return items.map((current, position) => (position === index ? item : current));
}

function removeAt<T>(items: T[], index: number): T[] {
  return items.filter((_, position) => position !== index);
}

/** The same document with every part open for changes. */
export function MinutesEditor({ minutes, names, onEdit }: Props) {
  const { decisions, action_items: tasks, topics } = minutes;

  function editTask(index: number, patch: Partial<ActionItem>) {
    onEdit({ action_items: replaceAt(tasks, index, { ...tasks[index], ...patch }) });
  }

  return (
    <>
      <MinutesSection title="Tóm tắt">
        <textarea className="textarea mn-grow" rows={3} aria-label="Tóm tắt" value={minutes.summary} onChange={(e) => onEdit({ summary: e.target.value })} />
      </MinutesSection>

      <MinutesSection title="Kết luận và quyết định" count={decisions.length}>
        {decisions.map((decision, index) => (
          <EditRow key={index} removeLabel={`Xóa quyết định ${index + 1}`} onRemove={() => onEdit({ decisions: removeAt(decisions, index) })}>
            <textarea className="textarea mn-grow" rows={1} aria-label={`Quyết định ${index + 1}`} value={decision.text} onChange={(e) => onEdit({ decisions: replaceAt(decisions, index, { ...decision, text: e.target.value }) })} />
          </EditRow>
        ))}
        <AddButton label="Thêm quyết định" onClick={() => onEdit({ decisions: [...decisions, { text: "", evidence_segment_id: null }] })} />
      </MinutesSection>

      <MinutesSection title="Công việc được giao" count={tasks.length}>
        <datalist id={PEOPLE_LIST_ID}>{names.map((name) => <option key={name} value={name} />)}</datalist>
        {tasks.map((task, index) => (
          <EditRow key={index} removeLabel={`Xóa công việc ${index + 1}`} onRemove={() => onEdit({ action_items: removeAt(tasks, index) })}>
            <div className="mn-task-fields">
              <label>Công việc<textarea className="textarea mn-grow" rows={1} value={task.task} onChange={(e) => editTask(index, { task: e.target.value })} /></label>
              <label>Người phụ trách<input className="input" list={PEOPLE_LIST_ID} value={task.owner} onChange={(e) => editTask(index, { owner: e.target.value })} /></label>
              <label>Thời hạn<input className="input" value={task.due_date} onChange={(e) => editTask(index, { due_date: e.target.value })} /></label>
            </div>
          </EditRow>
        ))}
        <AddButton label="Thêm công việc" onClick={() => onEdit({ action_items: [...tasks, { task: "", owner: "", due_date: "", evidence_segment_id: null }] })} />
      </MinutesSection>

      <MinutesSection title="Nội dung thảo luận">
        {topics.map((topic, index) => (
          <EditRow key={index} removeLabel={`Xóa chủ đề ${index + 1}`} onRemove={() => onEdit({ topics: removeAt(topics, index) })}>
            <input className="input" aria-label={`Chủ đề ${index + 1}`} value={topic} onChange={(e) => onEdit({ topics: replaceAt(topics, index, e.target.value) })} />
          </EditRow>
        ))}
        <AddButton label="Thêm chủ đề" onClick={() => onEdit({ topics: [...topics, ""] })} />
      </MinutesSection>
    </>
  );
}

function EditRow({ removeLabel, onRemove, children }: { removeLabel: string; onRemove: () => void; children: ReactNode }) {
  return (
    <div className="mn-edit-row">
      {children}
      <button className="btn sm ghost icon-only" aria-label={removeLabel} title={removeLabel} onClick={onRemove}><IconTrash size={16} /></button>
    </div>
  );
}

function AddButton({ label, onClick }: { label: string; onClick: () => void }) {
  return <button className="btn sm mn-add" onClick={onClick}><IconPlus size={15} />{label}</button>;
}
