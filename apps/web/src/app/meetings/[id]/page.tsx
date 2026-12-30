"use client";

import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { AppBar } from "@/components/layout/AppBar";
import { ChatPanel } from "@/features/chat/components/ChatPanel";
import { useChat } from "@/features/chat/hooks/useChat";
import { DocumentPane } from "@/features/documents/components/DocumentPane";
import { GuestQueue } from "@/features/guests/GuestQueue";
import { useGuests } from "@/features/guests/useGuests";
import { QuestionsPanel } from "@/features/questions/QuestionsPanel";
import { useQuestions } from "@/features/questions/useQuestions";
import { RecordingsProvider } from "@/features/recordings/clips";
import { LiveCaptions } from "@/features/meetings/components/LiveCaptions";
import { MobileRoomTabs, type MobileTab } from "@/features/meetings/components/MobileRoomTabs";
import { ParticipantsPanel } from "@/features/meetings/components/ParticipantsPanel";
import { HostControls, RoomBar, type Props as RoomBarProps } from "@/features/meetings/components/RoomBar";
import { useCall } from "@/features/livekit/call/CallProvider";
import { HandButton } from "@/features/hands/components/HandButton";
import { HandQueue } from "@/features/hands/components/HandQueue";
import { hasEmbeddedVideo, RoomStage } from "@/features/meetings/components/RoomStage";
import { TranscriptPanel } from "@/features/meetings/components/TranscriptPanel";
import { MinutesStage } from "@/features/minutes/components/MinutesStage";
import { PollPanel } from "@/features/polls/components/PollPanel";
import { PollPopup } from "@/features/polls/components/PollPopup";
import { PollStage } from "@/features/polls/components/PollStage";
import { RecordingStage } from "@/features/recordings/components/RecordingStage";
import { useRecordings } from "@/features/recordings/hooks/useRecordings";
import { usePolls } from "@/features/polls/hooks/usePolls";
import { IconClose } from "@/components/ui/Icons";
import { RoomSkeleton } from "@/components/ui/Skeleton";
import { useMeetingRoom } from "@/features/meetings/hooks/useMeetingRoom";
import type { SideTab, StageTab } from "@/features/meetings/roomView";
import { useSideWidth } from "@/features/meetings/hooks/useSideWidth";
import { api, availableRooms, NO_ROOMS } from "@/lib/api";
import { useRequireUser } from "@/lib/auth";
import { canManage as canManageRole } from "@/lib/format";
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
  const [side, setSide] = useState<SideTab | null>("transcript");
  const [mobilePane, setMobilePane] = useState<"stage" | "side" | null>(null);
  const [stageTab, setStageTab] = useState<StageTab>("video");
  const { call, barSlot } = useCall();
  const chat = useChat(room.detail ? params.id : "", user?.id ?? "", room, side === "chat");
  const questions = useQuestions(params.id);
  const role = room.participants.find((p) => p.user_id === user?.id)?.role ?? room.detail?.me.role;
  const canLetGuestsIn = !!role && canManageRole(role) && room.detail?.meeting.platform === "livekit";
  const guests = useGuests(params.id, room, canLetGuestsIn);
  const polls = usePolls(room.detail ? params.id : "", room);
  const { recordings, reload: reloadRecordings } = useRecordings(room.detail ? params.id : "", room);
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
      api.config().then((c) => setMeetRooms(availableRooms(c))).catch(() => {});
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

  // somebody starts presenting: everyone else is taken to the document, unless they are typing
  const presenterId = room.presenter?.user_id;
  useEffect(() => {
    if (!presenterId || !user || presenterId === user.id) return;
    if (document.activeElement?.matches("input, textarea, [contenteditable]")) return;
    setStageTab("docs");
    setMobilePane("stage");
    if (window.matchMedia("(max-width: 900px)").matches) setSide(null);
  }, [presenterId, user]);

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
  // a finished meeting has nothing left to join: no embedded call, just the documents
  const meetingOver = ["ended", "processing", "ready"].includes(room.status);
  const hasVideo = hasEmbeddedVideo(meeting) && !meetingOver;
  const shownPolls = meetingOver ? polls.polls.map((poll) => ({ ...poll, is_open: false })) : polls.polls; // the end closes them all
  // an empty documents tab is only of use to those who can still add one
  const showDocs = room.documents.length > 0 || (manage && !meetingOver);
  const stageTabs: StageTab[] = showDocs ? ["docs"] : [];
  if (shownPolls.length > 0) stageTabs.push("results");
  if (meetingOver && recordings.length > 0) stageTabs.push("recordings");
  const isRecording = !meetingOver && recordings.some((recording) => recording.status === "recording");
  if (room.hasMinutes || meetingOver) stageTabs.unshift("minutes"); // first, so it opens by itself once the call is over
  if (hasVideo) stageTabs.unshift("video");
  const shownStage = stageTabs.includes(stageTab) ? stageTab : stageTabs[0] ?? "docs"; // with nothing to show, the documents pane says so
  const hasPollPanel = !meetingOver || shownPolls.length > 0;
  const openSide = side === "polls" && !hasPollPanel ? "transcript" : side;
  const shownSide: SideTab = openSide ?? "transcript"; // stays rendered while closed, so its place is kept
  // on a phone: the call first in a LiveKit meeting, the minutes first when the meeting is over
  const firstPane = meetingOver || (hasVideo && meeting.platform === "livekit") ? "stage" : "side";
  const mobileTab: MobileTab = (mobilePane ?? firstPane) === "stage" && stageTabs.length > 0 ? shownStage : shownSide;
  const isStageOnMobile = mobileTab === shownStage;

  if (user.is_guest && meetingOver) {
    return (
      <main className="guest-page">
        <div className="card guest-card"><h1>Cuộc họp đã kết thúc</h1><p>Cảm ơn bạn đã tham gia.</p></div>
      </main>
    );
  }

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

  /** A second press on the open panel closes it, which leaves the whole width to the stage. */
  function toggleSide(tab: SideTab) {
    setSide(openSide === tab ? null : tab);
  }

  function showStage(tab: StageTab) {
    setStageTab(tab);
    setMobilePane("stage");
  }

  function showMobileTab(tab: MobileTab) {
    if (tab === "video" || tab === "docs" || tab === "results" || tab === "minutes" || tab === "recordings") {
      showStage(tab);
      setSide(null); // the panel is not on screen now, so new messages count as unread
      return;
    }
    setSide(tab);
    setMobilePane("side");
  }

  const barProps: Omit<RoomBarProps, "hostInCall"> = {
    meeting: meeting,
    status: room.status,
    canManage: manage,
    busy: busy,
    isOver: meetingOver,
    captionsOn: captionsOn,
    participantCount: room.participants.length,
    documentCount: room.documents.length,
    side: openSide,
    canAsk: room.segments.length > 0 && !user.is_guest,
    hasPollPanel: hasPollPanel,
    stageTab: shownStage,
    stageTabs: stageTabs,
    unreadCount: chat.unreadCount,
    waitingPollCount: shownPolls.filter((poll) => poll.is_open && poll.my_choices.length === 0).length,
    onToggleCaptions: toggleCaptions,
    isRecording: isRecording,
    onToggleRecording: () => run(async () => {
      await (isRecording ? api.stopRecording(meeting.id) : api.startRecording(meeting.id));
      reloadRecordings();
    }),
    onToggleSide: toggleSide,
    onStage: showStage,
    onOpenMeet: openMeet,
    onStart: () => run(() => api.startMeeting(meeting.id)),
    onEnd: endMeeting,
  };
  // in a call that is on screen, the host buttons sit with the other controls over the video
  const callBar = call?.meetingId === meeting.id ? barSlot : null; // on screen on every tab while in the call
  const hostInCall = callBar !== null;
  const isMyHandUp = room.hands.some((hand) => hand.user_id === me.user_id);

  return (
    <div className="room room-live">
      <RoomBar {...barProps} hostInCall={hostInCall} />
      {callBar && createPortal(
        <>
          {!meetingOver && <HandButton isUp={isMyHandUp} onToggle={() => (isMyHandUp ? room.lowerHand(me.user_id) : room.raiseHand())} />}
          <HostControls {...barProps} hostInCall={hostInCall} />
        </>,
        callBar,
      )}

      <MobileRoomTabs canAsk={room.segments.length > 0 && !user.is_guest} tab={mobileTab} stageTabs={stageTabs} hasPollPanel={hasPollPanel} unreadCount={chat.unreadCount} onTab={showMobileTab} />

      <div className="room-notes">
        {!room.connected && <div className="notice warn">Mất kết nối với máy chủ, đang thử kết nối lại…</div>}
        {room.botNote && <div className="notice">{room.botNote}</div>}
        {roomNote && <ClosableNotice warn={!roomNote.ok} text={roomNote.text} onClose={() => setRoomNote(null)} />}
        {actionError && <ClosableNotice warn text={actionError} onClose={() => setActionError("")} />}
        {room.notice && <ClosableNotice warn text={room.notice} onClose={room.clearNotice} />}
      </div>

      <div className={`room-body ${openSide === null ? "side-closed" : ""}`} style={{ "--side-w": `${sideWidth}px` } as React.CSSProperties}>

        {!meetingOver && <GuestQueue guests={guests} />}
        {!meetingOver && <HandQueue hands={room.hands} meId={me.user_id} canManage={manage} onLower={room.lowerHand} onLowerAll={room.lowerAllHands} />}
        <RecordingsProvider recordings={recordings}>
          <RoomStage
            meeting={meeting}
            userName={me.name}
            hasVideo={hasVideo}
            tab={shownStage}
            results={<PollStage polls={shownPolls} />}
            recordings={<RecordingStage title={meeting.title} recordings={recordings} canManage={manage} onDeleted={reloadRecordings} />}
            minutes={
              stageTabs.includes("minutes") && (
                <MinutesStage
                  meeting={meeting}
                  status={room.status}
                  canManage={manage}
                  segments={room.segments}
                  participants={room.participants}
                  onEvent={room.onEvent}
                />
              )
            }
            hiddenOnMobile={!isStageOnMobile}
            documents={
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
            }
            captions={
              captionsOn && !meetingOver && (
                <LiveCaptions captions={room.liveCaptions} translations={room.translations} lang={room.lang} connected={room.connected} />
              )
            }
          />
        </RecordingsProvider>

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
          className={`side-pane ${isStageOnMobile ? "mobile-room-pane-hide" : ""}`}
          aria-label="Bảng bên cạnh"
        >
          {shownSide === "transcript" && (
            <TranscriptPanel
              segments={room.segments}
              translations={room.translations}
              lang={room.lang}
              languages={languages}
              status={room.status}
              onLang={room.changeLang}
              speaking={room.speaking}
            />
          )}
          {shownSide === "ask" && (
            <RecordingsProvider recordings={recordings}>
              <QuestionsPanel questions={questions} />
            </RecordingsProvider>
          )}
          {shownSide === "chat" && <ChatPanel messages={chat.messages} meId={me.user_id} isOver={meetingOver} onSend={chat.send} />}
          {shownSide === "polls" && (
            <PollPanel
              polls={shownPolls}
              canManage={manage}
              isOver={meetingOver}
              onCreate={polls.create}
              onVote={polls.vote}
              onClosePoll={(pollId) => run(() => polls.close(pollId))}
              onShowOnStage={() => showStage("results")}
            />
          )}
          {shownSide === "people" && (
            <ParticipantsPanel
              meeting={room.detail.meeting}
              meId={me.user_id}
              isHost={myRole === "host"}
              canManage={manage}
              isOver={meetingOver}
              participants={room.participants}
              online={room.online}
              presenter={room.presenter}
              hands={room.hands}
              onChanged={room.refreshParticipants}
              status={room.status}
              onUpdate={room.updateMeeting}
              meetRooms={meetRooms}
              speaking={room.speaking}
              guests={guests}
            />
          )}
        </section>

        {side !== "polls" && <PollPopup polls={shownPolls} onVote={polls.vote} />}
      </div>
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
