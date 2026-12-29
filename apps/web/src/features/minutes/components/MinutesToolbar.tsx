"use client";

import { IconCheck, IconDownload, IconEdit, IconSparkles } from "@/components/ui/Icons";
import type { useMinutes } from "@/features/minutes/hooks/useMinutes";
import { api } from "@/lib/api";
import { dateTime } from "@/lib/format";

interface Props {
  meetingId: string;
  title: string;
  canManage: boolean;
  record: ReturnType<typeof useMinutes>;
}

/** State of the minutes and what can be done with them. */
export function MinutesToolbar({ meetingId, title, canManage, record }: Props) {
  if (record.isEditing) return <EditingBar record={record} />;

  const { isFinal, updatedAt } = record;
  const isBusy = record.busy !== "";
  return (
    <div className="minutes-bar">
      <span className={`status ${isFinal ? "ready" : ""}`}>{isFinal ? "Đã chốt" : "Bản nháp"}</span>
      {updatedAt && <span className="muted small truncate">Cập nhật {dateTime(updatedAt)}</span>}
      <div className="minutes-actions">
        <button className="btn sm ghost" onClick={() => api.exportMinutes(meetingId, "docx", title)}><IconDownload size={15} />Word</button>
        <button className="btn sm ghost" onClick={() => api.exportMinutes(meetingId, "md", title)}><IconDownload size={15} />Markdown</button>
        {canManage && (
          <>
            <button className="btn sm ghost" onClick={record.generate} disabled={isBusy}><IconSparkles size={15} />{record.busy === "generate" ? "Đang tạo…" : "Tạo lại"}</button>
            <button className="btn sm" onClick={record.startEditing} disabled={isBusy}><IconEdit size={15} />Sửa</button>
            {!isFinal && <button className="btn sm primary" onClick={() => record.save("final")} disabled={isBusy}><IconCheck size={15} />Chốt biên bản</button>}
          </>
        )}
      </div>
    </div>
  );
}

function EditingBar({ record }: { record: Props["record"] }) {
  const isBusy = record.busy !== "";
  return (
    <div className="minutes-bar">
      <span className="status processing">Đang sửa</span>
      {record.isDirty && <span className="muted small">Có thay đổi chưa lưu</span>}
      <div className="minutes-actions">
        <button className="btn sm" onClick={record.cancelEditing} disabled={isBusy}>Hủy</button>
        <button className="btn sm primary" onClick={() => record.save("draft")} disabled={isBusy || !record.isDirty}>{record.busy === "save" ? "Đang lưu…" : "Lưu"}</button>
      </div>
    </div>
  );
}
