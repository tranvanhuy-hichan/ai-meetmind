"use client";

import Link from "next/link";
import { IconBot, IconCaption, IconDoc, IconPresent, IconStop, IconTranscript, IconUsers, IconVideo } from "@/components/ui/Icons";
import type { MeetingStatus } from "@/lib/types";

export type SideTab = "transcript" | "people";
export type StageTab = "zoom" | "docs";

interface Props {
  meetingId: string;
  status: MeetingStatus;
  canManage: boolean;
  busy: boolean;
  meetUrl: string | null;
  platformName: string;
  showMinutes: boolean;
  isOver: boolean;
  captionsOn: boolean;
  side: SideTab;
  /** null when the room has no embedded Zoom, so documents are always on the stage. */
  stageTab: StageTab | null;
  onToggleCaptions: () => void;
  onSide: (tab: SideTab) => void;
  onStage: (tab: StageTab) => void;
  onOpenMeet: (url: string) => void;
  onStart: () => void;
  onEnd: () => void;
}

/** Bar at the bottom of the room: what is on screen, and the actions of the host. */
export function RoomControls(props: Props) {
  const { status, busy, meetUrl, side, stageTab, captionsOn } = props;
  const canCallBot = props.canManage && (status === "created" || status === "bot_failed");
  const isJoining = status === "bot_joining";
  const canEnd = props.canManage && (isJoining || status === "live");

  return (
    <div className="controls" role="toolbar" aria-label="Điều khiển phòng họp">
      <div className="controls-main">
        {!props.isOver && (
          <ControlButton label="Phụ đề" title={captionsOn ? "Tắt phụ đề trên màn hình" : "Bật phụ đề trên màn hình"} active={captionsOn} onClick={props.onToggleCaptions} icon={<IconCaption size={20} />} />
        )}
        <ControlButton desktopOnly label="Hội thoại" active={side === "transcript"} onClick={() => props.onSide("transcript")} icon={<IconTranscript size={20} />} />
        <ControlButton desktopOnly label="Thành viên" active={side === "people"} onClick={() => props.onSide("people")} icon={<IconUsers size={20} />} />
        {stageTab && (
          <ControlButton
            label="Tài liệu"
            active={stageTab === "docs"}
            onClick={() => props.onStage(stageTab === "docs" ? "zoom" : "docs")}
            icon={<IconPresent size={20} />}
          />
        )}
        {meetUrl && <ControlButton label={`Mở ${props.platformName === "Zoom" ? "Zoom" : "Meet"}`} title={`Mở ${props.platformName} ở cửa sổ riêng`} onClick={() => props.onOpenMeet(meetUrl)} icon={<IconVideo size={20} />} />}
        {props.showMinutes && (
          <Link className="ctl" href={`/meetings/${props.meetingId}/minutes`}>
            <span className="ctl-icon"><IconDoc size={20} /></span>
            Biên bản
          </Link>
        )}
      </div>
      {(canCallBot || canEnd) && (
        <div className="controls-end">
          {canCallBot && (
            <button className="btn primary" disabled={busy || !meetUrl} title={meetUrl ? "" : "Thêm link cuộc họp ở mục Thành viên trước"} onClick={props.onStart}>
              <IconBot />
              {status === "bot_failed" ? "Gọi lại bot" : "Gọi bot"}
            </button>
          )}
          {canEnd && (
            <button className="btn solid-danger" disabled={busy} onClick={props.onEnd}>
              <IconStop size={16} />
              {isJoining ? "Hủy bot" : "Kết thúc"}
            </button>
          )}
        </div>
      )}
    </div>
  );
}

interface ControlButtonProps {
  label: string;
  title?: string;
  icon: React.ReactNode;
  active?: boolean;
  desktopOnly?: boolean;
  onClick: () => void;
}

function ControlButton({ label, title, icon, active, desktopOnly = false, onClick }: ControlButtonProps) {
  const classes = ["ctl"];
  if (active) classes.push("active");
  if (desktopOnly) classes.push("desktop-only");
  return (
    <button className={classes.join(" ")} title={title} aria-pressed={active} onClick={onClick}>
      <span className="ctl-icon">{icon}</span>
      {label}
    </button>
  );
}
