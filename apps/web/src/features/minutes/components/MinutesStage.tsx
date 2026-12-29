"use client";

import { IconDoc, IconSparkles } from "@/components/ui/Icons";
import { MinutesSkeleton } from "@/components/ui/Skeleton";
import type { RoomEvents } from "@/features/meetings/hooks/useMeetingRoom";
import { MinutesEditor } from "@/features/minutes/components/MinutesEditor";
import { MinutesHeader } from "@/features/minutes/components/MinutesHeader";
import { MinutesReader } from "@/features/minutes/components/MinutesReader";
import { MinutesToolbar } from "@/features/minutes/components/MinutesToolbar";
import { useMinutes } from "@/features/minutes/hooks/useMinutes";
import type { MeetingStatus, MeetingSummary, Participant, Segment } from "@/lib/types";

interface Props {
  meeting: MeetingSummary;
  status: MeetingStatus;
  canManage: boolean;
  segments: Segment[];
  participants: Participant[];
  onEvent: RoomEvents["onEvent"];
}

/** Minutes in the large area of the room. The full transcript is in the panel beside it. */
export function MinutesStage({ meeting, status, canManage, segments, participants, onEvent }: Props) {
  const record = useMinutes(meeting.id, status, onEvent);
  const { minutes, edit } = record;
  const isPreparing = status === "ended" || status === "processing";

  if (record.isLoading) return <div className="minutes-body"><div className="mn-paper"><MinutesSkeleton /></div></div>;

  if (minutes === null) {
    return (
      <div className="minutes-body">
        {record.error && <div className="notice warn" role="alert">{record.error}</div>}
        <NoMinutes
          isPreparing={isPreparing || record.busy === "generate"}
          hasTranscript={segments.length > 0}
          canGenerate={canManage}
          onGenerate={record.generate}
        />
      </div>
    );
  }

  return (
    <>
      <MinutesToolbar meetingId={meeting.id} title={meeting.title} canManage={canManage} record={record} />
      <div className="minutes-body">
        {record.error && <div className="notice warn" role="alert">{record.error}</div>}
        <article className="mn-paper">
          <MinutesHeader meeting={meeting} participants={participants} />
          {record.isEditing ? (
            <MinutesEditor minutes={minutes} names={participants.map((person) => person.name)} onEdit={edit} />
          ) : (
            <MinutesReader minutes={minutes} segments={segments} tasks={record.tasks} onToggleTask={record.toggleTask} />
          )}
        </article>
      </div>
    </>
  );
}

interface NoMinutesProps {
  isPreparing: boolean;
  hasTranscript: boolean;
  canGenerate: boolean;
  onGenerate: () => void;
}

function NoMinutes({ isPreparing, hasTranscript, canGenerate, onGenerate }: NoMinutesProps) {
  if (isPreparing) {
    return <div className="empty" role="status"><IconSparkles />AI đang soạn biên bản. Biên bản sẽ tự hiện ở đây.</div>;
  }
  if (!hasTranscript) {
    return <div className="empty"><IconDoc />Chưa có lời nói nào được ghi để lập biên bản.</div>;
  }
  return (
    <div className="empty">
      <IconDoc />Chưa có biên bản.
      {canGenerate && <button className="btn primary" onClick={onGenerate}><IconSparkles size={16} />Tạo biên bản bằng AI</button>}
    </div>
  );
}
