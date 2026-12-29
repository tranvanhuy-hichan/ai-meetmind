"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { RoomEvents } from "@/features/meetings/hooks/useMeetingRoom";
import { api } from "@/lib/api";
import type { MeetingStatus, MinutesData, MinutesResponse, Task } from "@/lib/types";

const EMPTY: MinutesData = { summary: "", topics: [], decisions: [], action_items: [] };

type Activity = "" | "generate" | "save";

/** Minutes of one meeting. New ones from the server never replace edits that are not saved yet. */
export function useMinutes(meetingId: string, meetingStatus: MeetingStatus, onEvent: RoomEvents["onEvent"]) {
  const [saved, setSaved] = useState<MinutesResponse | null>(null);
  const [edited, setEdited] = useState<MinutesData | null>(null);
  const [isEditing, setIsEditing] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [busy, setBusy] = useState<Activity>("");
  const [error, setError] = useState("");
  const isDirty = edited !== null;
  const isDirtyRef = useRef(isDirty);
  isDirtyRef.current = isDirty;

  const load = useCallback(async () => {
    try {
      const latest = await api.getMinutes(meetingId);
      if (!isDirtyRef.current) setSaved(latest);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không tải được biên bản");
    } finally {
      setIsLoading(false);
    }
  }, [meetingId]);

  useEffect(() => {
    load();
  }, [load, meetingStatus]);

  useEffect(() => {
    return onEvent((event) => {
      if (event.type === "minutes.ready") load();
    });
  }, [onEvent, load]);

  async function run(task: Activity, action: () => Promise<MinutesResponse>) {
    setBusy(task);
    setError("");
    try {
      setSaved(await action());
      setEdited(null);
      setIsEditing(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Thao tác không thành công");
    } finally {
      setBusy("");
    }
  }

  const minutes = edited ?? saved?.minutes ?? null;

  function generate() {
    if (minutes !== null && !window.confirm("Tạo lại sẽ thay thế toàn bộ biên bản hiện tại. Tiếp tục?")) return;
    run("generate", () => api.generateMinutes(meetingId));
  }

  async function toggleTask(task: Task) {
    setError("");
    try {
      await api.setTaskDone(task.id, !task.is_done);
      const replace = (item: Task) => (item.id === task.id ? { ...item, is_done: !task.is_done } : item);
      setSaved((current) => current && { ...current, tasks: current.tasks.map(replace) });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không cập nhật được công việc");
    }
  }

  function cancelEditing() {
    if (isDirty && !window.confirm("Bỏ các thay đổi chưa lưu?")) return;
    setEdited(null);
    isDirtyRef.current = false;
    setIsEditing(false);
    load(); // a newer version may have arrived meanwhile
  }

  return {
    minutes,
    tasks: saved?.tasks ?? [],
    toggleTask,
    isEditing,
    isFinal: saved?.status === "final",
    updatedAt: saved?.updated_at ?? null,
    isLoading,
    isDirty,
    busy,
    error,
    edit: (patch: Partial<MinutesData>) => setEdited({ ...(minutes ?? EMPTY), ...patch }),
    startEditing: () => setIsEditing(true),
    cancelEditing,
    generate,
    save: (status: "draft" | "final") => run("save", () => api.saveMinutes(meetingId, minutes ?? EMPTY, status)),
  };
}
