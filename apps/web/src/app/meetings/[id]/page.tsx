"use client";

import { useEffect, useState } from "react";
import { AppBar } from "@/components/layout/AppBar";
import { DocumentPane } from "@/features/documents/components/DocumentPane";
import { InviteCode } from "@/features/meetings/components/InviteCode";
import { LiveCaptions } from "@/features/meetings/components/LiveCaptions";
import { ParticipantsPanel } from "@/features/meetings/components/ParticipantsPanel";
import { RoomClock } from "@/features/meetings/components/RoomClock";
import { RoomControls, type SideTab, type StageTab } from "@/features/meetings/components/RoomControls";
import { TranscriptPanel } from "@/features/meetings/components/TranscriptPanel";
import { ZoomEmbed } from "@/features/meetings/components/ZoomEmbed";
import { IconCaption, IconClose, IconDoc, IconUsers } from "@/components/ui/Icons";
import { RoomSkeleton } from "@/components/ui/Skeleton";
import { useMeetingRoom } from "@/features/meetings/hooks/useMeetingRoom";
import { useSideWidth } from "@/features/meetings/hooks/useSideWidth";
import { api, NO_ROOMS } from "@/lib/api";
import { useRequireUser } from "@/lib/auth";
import { canManage as canManageRole, PLATFORM_LABEL, STATUS_LABEL } from "@/lib/format";
import type { Language } from "@/lib/types";

const CAPTIONS_KEY = "meetmind.captions";

/** Opens the meeting (Meet or Zoom) in its own window, on the left, so the room can sit beside it. */
function openMeet(url: string) {
  const width = Math.round(window.screen.availWidth * 0.55);
  const popup = window.open(url, "meetmind-meet", `popup=yes,width=${width},height=${window.screen.availHeight},left=0,top=0`);
  if (!popup) window.open(url, "_blank", "noopener");
}

export default function RoomPage({ params }: { params: { id: string } }) {
  const { user } = useRequireUser();
  const room = useMeetingRoom(user ? params.id : "");
  const { width: sideWidth, startResize, resetWidth } = useSideWidth();
  const [languages, setLanguages] = useState<Language[]>([]);
  const [side, setSide] = useState<SideTab>("transcript");
  const [mobileTab, setMobileTab] = useState<SideTab | "stage">("transcript");
  const [stageTab, setStageTab] = useState<StageTab>("zoom");
  const [captionsOn, setCaptionsOn] = useState(true);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState("");
  const [meetRooms, setMeetRooms] = useState(NO_ROOMS);
  const [roomNote, setRoomNote] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    try {
      setCaptionsOn(localStorage.getItem(CAPTIONS_KEY) !== "off");
    } catch {
      /* storage blocked: captions stay on */
    }
  }, []);

  useEffect(() => {
    if (user) {
      api.languages().then(setLanguages).catch(() => {});
      api.config().then((c) => setMeetRooms({ meet: c.meet_rooms, zoom: c.zoom_rooms })).catch(() => {});
    }
  }, [user]);

  // Google sends the browser back here with ?meet=ok or ?meet=error&msg=...
  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    const result = q.get("meet");
    if (!result) return;
    setRoomNote(result === "ok" ? { ok: true, text: "Đã tạo phòng họp cho phiên này. Link đã được lưu." } : { ok: false, text: q.get("msg") || "Không tạo được phòng Meet" });
    window.history.replaceState(null, "", window.location.pathname);
  }, []);

  if (!user) return null;
  if (room.error) {
    return (
      <div className="room">
        <AppBar user={user}><div className="grow" /></AppBar>
        <div className="card empty">
          <h1>Không mở được phiên họp</h1>
          {room.error}
        </div>
      </div>
    );
  }
  if (!room.detail) {
    return <RoomSkeleton />;
  }

  const { meeting, me } = room.detail;
  const myRole = room.participants.find((p) => p.user_id === me.user_id)?.role ?? me.role;
  const manage = canManageRole(myRole);
  const live = room.status === "bot_joining" || room.status === "live";
  const meetUrl = room.detail.meeting.meet_url;
  // a finished meeting has nothing left to join: no embedded Zoom, just the documents
  const meetingOver = ["ended", "processing", "ready"].includes(room.status);
  const hasZoom = meeting.platform === "zoom" && !!room.detail.meeting.meet_url && !meetingOver;
  const platformName = PLATFORM_LABEL[meeting.platform ?? "meet"];
  const showMinutes = room.hasMinutes || meetingOver;

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setActionError("");
    try {
      await action();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Thao tác không thành công");
    } finally {
      setBusy(false);
    }
  }

  function toggleCaptions() {
    const next = !captionsOn;
    setCaptionsOn(next);
    try {
      localStorage.setItem(CAPTIONS_KEY, next ? "on" : "off");
    } catch {
      /* storage blocked: applies to this visit only */
    }
  }

  function endMeeting() {
    // cancelling a bot that is still joining loses nothing, so it needs no confirmation
    const confirmed = room.status === "bot_joining" || window.confirm("Kết thúc cuộc họp và tạo biên bản?");
    if (confirmed) run(() => api.endMeeting(meeting.id));
  }

  function showSide(tab: SideTab) {
    setSide(tab);
    setMobileTab(tab);
  }

  function showStage(tab: StageTab) {
    setStageTab(tab);
    setMobileTab("stage");
  }

  return (
    <div className="room">
      <AppBar user={user}>
        <strong className="rh-title truncate">{meeting.title}</strong>
        <span className={`status ${room.status}`}>
          {live && <span className="live-dot" />}
          {STATUS_LABEL[room.status]}
        </span>
        {meeting.started_at && (
          <>
            <span className="rh-sep" />
            <RoomClock running={!meetingOver} startedAt={meeting.started_at} endedAt={meeting.ended_at} />
          </>
        )}
        <div className="grow" />
        {manage && meeting.invite_code && !meetingOver && <InviteCode code={meeting.invite_code} />}
      </AppBar>

      {/* Mobile Tab Switcher */}
      <div className="mobile-room-tab-bar" role="tablist">
        <button
          role="tab"
          aria-selected={mobileTab === "transcript"}
          className={`mobile-rtab ${mobileTab === "transcript" ? "active" : ""}`}
          onClick={() => showSide("transcript")}
        >
          <IconCaption size={15} />
          <span>Hội thoại</span>
        </button>
        <button
          role="tab"
          aria-selected={mobileTab === "stage"}
          className={`mobile-rtab ${mobileTab === "stage" ? "active" : ""}`}
          onClick={() => setMobileTab("stage")}
        >
          <IconDoc size={15} />
          <span>Tài liệu {room.documents.length > 0 ? `(${room.documents.length})` : ""}</span>
        </button>
        <button
          role="tab"
          aria-selected={mobileTab === "people"}
          className={`mobile-rtab ${mobileTab === "people" ? "active" : ""}`}
          onClick={() => showSide("people")}
        >
          <IconUsers size={15} />
          <span>Thành viên ({room.participants.length})</span>
        </button>
      </div>

      <div className="room-notes">
        {!room.connected && <div className="notice warn">Mất kết nối với máy chủ, đang thử kết nối lại…</div>}
        {room.botNote && <div className="notice">{room.botNote}</div>}
        {roomNote && <ClosableNotice warn={!roomNote.ok} text={roomNote.text} onClose={() => setRoomNote(null)} />}
        {actionError && <ClosableNotice warn text={actionError} onClose={() => setActionError("")} />}
        {room.notice && <ClosableNotice warn text={room.notice} onClose={room.clearNotice} />}
      </div>

      <div className="room-body" style={{ "--side-w": `${sideWidth}px` } as React.CSSProperties}>
        <div className={`stage ${hasZoom && stageTab === "zoom" ? "stage-video" : ""} ${mobileTab !== "stage" ? "mobile-room-pane-hide" : ""}`}>
          {hasZoom && (
            <div className="tabs stage-tabs" role="tablist">
              <button
                role="tab"
                aria-selected={stageTab === "zoom"}
                className={`tab ${stageTab === "zoom" ? "active" : ""}`}
                onClick={() => setStageTab("zoom")}
              >
                Zoom
              </button>
              <button
                role="tab"
                aria-selected={stageTab === "docs"}
                className={`tab ${stageTab === "docs" ? "active" : ""}`}
                onClick={() => setStageTab("docs")}
              >
                Tài liệu{room.documents.length > 0 ? ` (${room.documents.length})` : ""}
              </button>
            </div>
          )}
          {hasZoom && meetUrl && (
            // stays mounted while the documents tab is open, so the video does not drop out of the meeting
            <section className="zoom-pane" hidden={stageTab !== "zoom"} aria-label="Cuộc họp Zoom">
              <ZoomEmbed meetingId={meeting.id} url={meetUrl} />
            </section>
          )}
          <div className="stage-docs" hidden={hasZoom && stageTab !== "docs"}>
            <DocumentPane
              meetingId={meeting.id}
              meId={me.user_id}
              canManage={manage}
              documents={room.documents}
              participants={room.participants}
              presenter={room.presenter}
              position={room.position}
              requests={room.requests}
              onClaim={room.claim}
              onRelease={room.release}
              onGrant={room.grant}
              onMove={room.move}
              onDismissRequest={room.dismissRequest}
            />
          </div>
          {captionsOn && !meetingOver && (
            <LiveCaptions captions={room.liveCaptions} translations={room.translations}
              lang={room.lang} connected={room.connected} />
          )}
        </div>

        <div
          className="splitter"
          role="separator"
          aria-orientation="vertical"
          aria-label="Kéo để đổi kích thước"
          title="Kéo để đổi kích thước"
          onPointerDown={startResize}
          onDoubleClick={resetWidth}
        />

        <section
          className={`side-pane ${mobileTab === "stage" ? "mobile-room-pane-hide" : ""}`}
          aria-label="Hội thoại và thành viên"
        >
          <div className="tabs desktop-side-tabs" role="tablist">
            <button
              role="tab"
              aria-selected={side === "transcript"}
              className={`tab ${side === "transcript" ? "active" : ""}`}
              onClick={() => setSide("transcript")}
            >
              Hội thoại
            </button>
            <button
              role="tab"
              aria-selected={side === "people"}
              className={`tab ${side === "people" ? "active" : ""}`}
              onClick={() => setSide("people")}
            >
              Thành viên ({room.participants.length})
            </button>
          </div>
          {side === "transcript" ? (
            <TranscriptPanel
              segments={room.segments}
              translations={room.translations}
              lang={room.lang}
              languages={languages}
              status={room.status}
              onLang={room.changeLang}
              speaking={room.speaking}
            />
          ) : (
            <ParticipantsPanel
              meeting={room.detail.meeting}
              meId={me.user_id}
              isHost={myRole === "host"}
              canManage={manage}
              participants={room.participants}
              online={room.online}
              presenter={room.presenter}
              onChanged={room.refreshParticipants}
              onMeetUrl={room.setMeetUrl}
              meetRooms={meetRooms}
              speaking={room.speaking}
            />
          )}
        </section>
      </div>

      <RoomControls
        meetingId={meeting.id}
        status={room.status}
        canManage={manage}
        busy={busy}
        meetUrl={meetUrl}
        platformName={platformName}
        showMinutes={showMinutes}
        isOver={meetingOver}
        captionsOn={captionsOn}
        side={side}
        stageTab={hasZoom ? stageTab : null}
        onToggleCaptions={toggleCaptions}
        onSide={showSide}
        onStage={showStage}
        onOpenMeet={openMeet}
        onStart={() => run(() => api.startMeeting(meeting.id))}
        onEnd={endMeeting}
      />
    </div>
  );
}

function ClosableNotice({ text, warn, onClose }: { text: string; warn: boolean; onClose: () => void }) {
  return (
    <div className={`notice ${warn ? "warn" : ""}`} role="status">
      <span className="grow">{text}</span>
      <button className="btn sm ghost icon-only" aria-label="Đóng thông báo" onClick={onClose}><IconClose size={16} /></button>
    </div>
  );
}
