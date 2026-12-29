import { parseTime, STATUS_LABEL } from "@/lib/format";
import type { MeetingSummary } from "@/lib/types";

export function isPlanned(meeting: MeetingSummary): boolean {
  return meeting.status === "created" && meeting.scheduled_at !== null && !meeting.is_live;
}

export function getStatusLabel(meeting: MeetingSummary): string {
  const isRecording = meeting.status === "live" || meeting.status === "bot_joining";
  if (meeting.is_live && !isRecording) return "Đang có người"; // a LiveKit room before the recording starts
  if (isPlanned(meeting)) return "Đã lên lịch";
  return STATUS_LABEL[meeting.status];
}

/** The time that matters to a reader: when it started, will start, or was created. */
export function getMeetingTime(meeting: MeetingSummary): string | null {
  return meeting.started_at ?? meeting.scheduled_at ?? meeting.created_at;
}

/** Whole minutes until the planned start; negative once it has passed. */
export function getMinutesLeft(scheduledAt: string): number {
  return Math.ceil((parseTime(scheduledAt).getTime() - Date.now()) / 60_000);
}
