"use client";

import { useState } from "react";
import { IconCheck, IconCopy, IconEdit, IconExternal } from "@/components/ui/Icons";
import { api, type Rooms } from "@/lib/api";
import { PLATFORM_LABEL } from "@/lib/format";
import type { MeetingSummary } from "@/lib/types";

interface Props {
  meeting: MeetingSummary;
  canManage: boolean;
  meetRooms: Rooms;
  onMeetUrl: (url: string | null) => Promise<unknown>;
}

/** Link of a meeting held on Google Meet or Zoom: copy, open, edit, or have a room created. */
export function MeetingLink({ meeting, canManage, meetRooms, onMeetUrl }: Props) {
  const isZoom = meeting.platform === "zoom";
  const platformName = PLATFORM_LABEL[meeting.platform ?? "meet"];
  const [url, setUrl] = useState(meeting.meet_url ?? "");
  const [urlState, setUrlState] = useState<"idle" | "saving" | "saved" | string>("idle");
  const [roomBusy, setRoomBusy] = useState(false);
  const [roomError, setRoomError] = useState("");

  async function createRoom() {
    setRoomBusy(true);
    setRoomError("");
    try {
      window.location.href = (await api.createMeetRoom(meeting.id)).authorize_url;
    } catch (e) {
      setRoomError(e instanceof Error ? e.message : "Không tạo được phòng");
      setRoomBusy(false);
    }
  }

  async function saveUrl() {
    setUrlState("saving");
    try {
      await onMeetUrl(url.trim() || null);
      setUrlState("saved");
    } catch (e) {
      setUrlState(e instanceof Error ? e.message : "Không lưu được");
    }
  }

  const platformKey = meeting.platform ?? "meet";
  const canCreate = meetRooms[platformKey];
  const hasLink = !!meeting.meet_url;
  const [editing, setEditing] = useState(!hasLink && canManage);
  const [linkCopied, setLinkCopied] = useState(false);

  async function copyLink() {
    if (!meeting.meet_url) return;
    try {
      await navigator.clipboard.writeText(meeting.meet_url);
      setLinkCopied(true);
      setTimeout(() => setLinkCopied(false), 1500);
    } catch {
      /* clipboard blocked: the link is still visible to copy by hand */
    }
  }

  async function save() {
    await saveUrl();
    setEditing(false);
  }

  return (
    <section className="pp-section">
      <div className="pp-title">
        <span>Link {platformName}</span>
        {urlState === "saved" && <span className="pp-ok"><IconCheck size={13} />Đã lưu</span>}
      </div>

      {editing && canManage ? (
        <div className="col" style={{ gap: 8 }}>
          <input
            id="meet-url"
            className="input"
            autoFocus
            placeholder={isZoom ? "https://zoom.us/j/…" : "https://meet.google.com/…"}
            value={url}
            onChange={(e) => { setUrl(e.target.value); setUrlState("idle"); }}
            onKeyDown={(e) => { if (e.key === "Enter") save(); }}
          />
          <div className="row" style={{ gap: 8 }}>
            <button className="btn sm primary" disabled={urlState === "saving" || url === (meeting.meet_url ?? "")} onClick={save}>Lưu</button>
            {hasLink && <button className="btn sm" onClick={() => { setUrl(meeting.meet_url ?? ""); setEditing(false); setUrlState("idle"); }}>Hủy</button>}
          </div>
        </div>
      ) : hasLink ? (
        <div className="pp-link">
          <span className="pp-link-text truncate" title={meeting.meet_url ?? ""}>{meeting.meet_url}</span>
          <button className="pp-icon" onClick={copyLink} title="Chép link" aria-label="Chép link">
            {linkCopied ? <IconCheck size={15} /> : <IconCopy size={15} />}
          </button>
          <a className="pp-icon" href={meeting.meet_url ?? "#"} target="_blank" rel="noopener noreferrer" title={`Mở ${platformName}`} aria-label={`Mở ${platformName}`}>
            <IconExternal size={15} />
          </a>
          {canManage && (
            <button className="pp-icon" onClick={() => setEditing(true)} title="Sửa link" aria-label="Sửa link">
              <IconEdit size={15} />
            </button>
          )}
        </div>
      ) : (
        <div className="muted small">Chưa có link{canManage ? "" : "; chủ trì sẽ thêm"}</div>
      )}

      {canManage && (
        <div className="row" style={{ gap: 10, flexWrap: "wrap" }}>
          {canCreate ? (
            <button type="button" className="btn sm" disabled={roomBusy} onClick={createRoom}>
              {roomBusy ? (isZoom ? "Đang mở Zoom…" : "Đang mở Google…") : hasLink ? `Tạo ${isZoom ? "cuộc họp Zoom" : "phòng Meet"} mới` : `Tạo ${isZoom ? "cuộc họp Zoom" : "phòng Meet"} tự động`}
            </button>
          ) : (
            !isZoom && !hasLink && <a href="https://meet.new" target="_blank" rel="noopener noreferrer" className="small">Tạo phòng Google Meet mới (mở tab mới)</a>
          )}
        </div>
      )}
      {roomError && <span className="error small">{roomError}</span>}
      {urlState !== "idle" && urlState !== "saved" && urlState !== "saving" && <span className="error small">{urlState}</span>}
    </section>
  );
}
