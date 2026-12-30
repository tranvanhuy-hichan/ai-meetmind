"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import {
  IconArrowLeft, IconBot, IconCaption, IconChat, IconExternal, IconMic, IconRecord, IconPoll, IconStop, IconTranscript, IconUsers, IconSparkles } from "@/components/ui/Icons";
import { RoomClock } from "@/features/meetings/components/RoomClock";
import type { SideTab, StageTab } from "@/features/meetings/roomView";
import { PLATFORM_LABEL, STATUS_LABEL } from "@/lib/format";
import type { MeetingStatus, MeetingSummary } from "@/lib/types";

export interface Props {
  meeting: MeetingSummary;
  status: MeetingStatus;
  canManage: boolean;
  busy: boolean;
  isOver: boolean;
  captionsOn: boolean;
  participantCount: number;
  documentCount: number;
  unreadCount: number;
  /** Open polls this person has not voted in. */
  waitingPollCount: number;
  /** null when the side panel is closed. */
  side: SideTab | null;
  stageTab: StageTab;
  /** What the stage can show; with a single choice there is nothing to switch. */
  stageTabs: StageTab[];
  hasPollPanel: boolean;
  /** There is something said to ask about. */
  canAsk: boolean;
  isRecording: boolean;
  onToggleRecording: () => void;
  /** The host buttons are in the bar of the call, not up here. */
  hostInCall: boolean;
  onToggleCaptions: () => void;
  onToggleSide: (tab: SideTab) => void;
  onStage: (tab: StageTab) => void;
  onOpenMeet: (url: string) => void;
  onStart: () => void;
  onEnd: () => void;
}

/** A LiveKit room has no bot to speak of. */
const LIVEKIT_STATUS: Partial<Record<MeetingStatus, string>> = { bot_joining: "Đang kết nối", bot_failed: "Phiên âm lỗi" };

/** The only bar of the room: where you are, what is on screen, and the action of the host. */
export function RoomBar(props: Props) {
  const { meeting, status, side, stageTab, captionsOn } = props;
  const isLive = status === "bot_joining" || status === "live";
  const meetUrl = props.isOver ? null : meeting.meet_url;
  const stageLabels: Record<StageTab, string> = {
    video: meeting.platform === "zoom" ? "Zoom" : "Phòng họp",
    minutes: "Biên bản",
    docs: "Tài liệu",
    results: "Kết quả phiếu",
    recordings: "Bản ghi",
  };
  const platformName = PLATFORM_LABEL[meeting.platform ?? "meet"];

  return (
    <header className="roombar">
      <Link href="/" className="bar-button" aria-label="Về trang chủ" title="Về trang chủ"><IconArrowLeft size={20} /></Link>
      <strong className="bar-title truncate" title={meeting.title}>{meeting.title}</strong>
      <span className={`status ${status}`}>
        {isLive && <span className="live-dot" />}
        {(meeting.platform === "livekit" && LIVEKIT_STATUS[status]) || STATUS_LABEL[status]}
      </span>
      {props.isRecording && <span className={`status live recording-badge ${props.canManage ? "has-button" : ""}`} role="status"><IconMic size={13} />Đang ghi âm</span>}
      {meeting.started_at && <RoomClock running={!props.isOver} startedAt={meeting.started_at} endedAt={meeting.ended_at} />}

      {props.stageTabs.length > 1 && (
        <div className="bar-switch" role="tablist" aria-label="Nội dung chính">
          {props.stageTabs.map((tab) => (
            <SwitchTab key={tab} label={stageLabels[tab]} count={tab === "docs" ? props.documentCount : 0} active={stageTab === tab} onClick={() => props.onStage(tab)} />
          ))}
        </div>
      )}

      <div className="bar-tools">
        {!props.isOver && (
          <BarButton label="Phụ đề" hint={captionsOn ? "Tắt phụ đề trên màn hình" : "Bật phụ đề trên màn hình"} active={captionsOn} onClick={props.onToggleCaptions} icon={<IconCaption size={20} />} />
        )}
        {meetUrl && <BarButton label={meeting.platform === "zoom" ? "Mở Zoom" : "Mở Meet"} hint={`Mở ${platformName} ở cửa sổ riêng`} onClick={() => props.onOpenMeet(meetUrl)} icon={<IconExternal size={20} />} />}
        <BarButton desktopOnly label="Hội thoại" active={side === "transcript"} onClick={() => props.onToggleSide("transcript")} icon={<IconTranscript size={20} />} />
        <BarButton desktopOnly label="Chat" badge={props.unreadCount} active={side === "chat"} onClick={() => props.onToggleSide("chat")} icon={<IconChat size={20} />} />
        {props.hasPollPanel && (
          <BarButton desktopOnly label="Bỏ phiếu" badge={props.waitingPollCount} active={side === "polls"} onClick={() => props.onToggleSide("polls")} icon={<IconPoll size={20} />} />
        )}
        {props.canAsk && (
          <BarButton desktopOnly label="Hỏi đáp" active={side === "ask"} onClick={() => props.onToggleSide("ask")} icon={<IconSparkles size={20} />} />
        )}
        <BarButton desktopOnly label="Thành viên" count={props.participantCount} active={side === "people"} onClick={() => props.onToggleSide("people")} icon={<IconUsers size={20} />} />
        {!props.hostInCall && <HostControls {...props} />}
      </div>
    </header>
  );
}

/** What only the host and co-hosts can do with the meeting: record it and end it. */
export function HostControls(props: Props) {
  const { meeting, status, isRecording } = props;
  return (
    <>
      {props.canManage && status === "live" && meeting.platform === "livekit" && (
        <button className={`btn sm record-toggle ${isRecording ? "on" : ""}`} aria-label={isRecording ? "Dừng ghi âm" : "Ghi âm"} disabled={props.busy} onClick={props.onToggleRecording}>
          <IconRecord size={16} /><span>{isRecording ? "Dừng ghi âm" : "Ghi âm"}</span>
        </button>
      )}
      <HostAction {...props} />
    </>
  );
}

/** Start or stop transcribing the meeting. */
function HostAction({ meeting, status, canManage, busy, onStart, onEnd }: Props) {
  if (!canManage) return null;

  const isLiveKit = meeting.platform === "livekit";
  // a LiveKit room is transcribed as soon as someone enters it; the button is only there to try again after a failure
  if (status === "bot_failed" || (status === "created" && !isLiveKit)) {
    const isReady = isLiveKit || !!meeting.meet_url;
    let label = status === "bot_failed" ? "Gọi lại bot" : "Gọi bot";
    if (isLiveKit) label = "Phiên âm lại";
    return (
      <button className="btn sm primary" disabled={busy || !isReady} title={isReady ? "" : "Thêm link cuộc họp ở mục Thành viên trước"} onClick={onStart}>
        <IconBot size={16} />{label}
      </button>
    );
  }

  if (status === "bot_joining" || status === "live") {
    const label = status === "live" ? "Kết thúc" : isLiveKit ? "Hủy" : "Hủy bot";
    return (
      <button className="btn sm solid-danger bar-end" aria-label={label} disabled={busy} onClick={onEnd}>
        <IconStop size={14} /><span>{label}</span>
      </button>
    );
  }
  return null;
}

function SwitchTab({ label, count = 0, active, onClick }: { label: string; count?: number; active: boolean; onClick: () => void }) {
  return (
    <button role="tab" aria-selected={active} className={active ? "active" : ""} onClick={onClick}>
      {label}{count > 0 ? ` (${count})` : ""}
    </button>
  );
}

interface BarButtonProps {
  /** Written next to the icon where there is room for it. */
  label: string;
  hint?: string;
  icon: ReactNode;
  count?: number;
  /** Something new is waiting here. */
  badge?: number;
  active?: boolean;
  desktopOnly?: boolean;
  onClick: () => void;
}

function BarButton({ label, hint = label, icon, count, badge = 0, active, desktopOnly = false, onClick }: BarButtonProps) {
  const classes = ["bar-button"];
  if (active) classes.push("active");
  if (desktopOnly) classes.push("desktop-only");
  return (
    <button className={classes.join(" ")} aria-label={label} title={hint} aria-pressed={active} onClick={onClick}>
      {icon}
      <span className="bar-label">{label}</span>
      {count !== undefined && <span className="num">{count}</span>}
      {badge > 0 && <span className="unread num">{badge}</span>}
    </button>
  );
}
