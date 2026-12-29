"use client";

import { useState } from "react";
import { ChoicePills } from "@/components/ui/ChoicePills";
import { fromLocalInput, ScheduleField, toLocalInput } from "@/features/meetings/components/ScheduleField";
import type { MeetingPatch } from "@/lib/api";
import { parseTime } from "@/lib/format";
import type { MeetingStatus, MeetingSummary } from "@/lib/types";

interface Props {
  meeting: MeetingSummary;
  status: MeetingStatus;
  onUpdate: (patch: MeetingPatch) => Promise<unknown>;
}

/** What the host may still change about a meeting: who can walk in, and when it starts. */
export function MeetingSettings({ meeting, status, onUpdate }: Props) {
  const savedTime = meeting.scheduled_at ? toLocalInput(parseTime(meeting.scheduled_at)) : "";
  const [time, setTime] = useState(savedTime);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState("");

  async function update(patch: MeetingPatch) {
    setIsSaving(true);
    setError("");
    try {
      await onUpdate(patch);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không lưu được thay đổi");
    } finally {
      setIsSaving(false);
    }
  }

  return (
    <section className="pp-section">
      <div className="pp-title"><span>Thiết lập phiên</span></div>
      <ChoicePills
        label="Ai vào được"
        value={meeting.invite_only}
        disabled={isSaving}
        onChange={(invite_only) => update({ invite_only })}
        choices={[{ value: false, label: "Cả tổ chức" }, { value: true, label: "Người được mời" }]}
      />
      {!meeting.invite_only && <span className="muted small">Thành viên tổ chức thấy phiên này khi đang diễn ra và vào được không cần mã.</span>}
      {status === "created" && (
        <>
          <ScheduleField id="meeting-time" label="Giờ hẹn" value={time} onChange={setTime} />
          {time !== savedTime && (
            <button className="btn sm primary" style={{ alignSelf: "flex-start" }} disabled={isSaving} onClick={() => update({ scheduled_at: fromLocalInput(time) })}>
              {time ? "Lưu giờ hẹn" : "Bỏ giờ hẹn"}
            </button>
          )}
        </>
      )}
      {error && <span className="error small" role="alert">{error}</span>}
    </section>
  );
}
