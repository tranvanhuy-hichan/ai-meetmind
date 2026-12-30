"use client";

import { useState } from "react";
import { createPortal } from "react-dom";
import { LiveKitRoom, RoomAudioRenderer } from "@livekit/components-react";
import { DisconnectReason } from "livekit-client";
import type { Call } from "@/features/livekit/call/CallProvider";
import { MiniCall, MiniView } from "@/features/livekit/call/MiniCall";
import { FloatingWindowContext, useFloatingWindow } from "@/features/livekit/call/pictureInPicture";
import { MediaControls } from "@/features/livekit/components/MediaControls";
import { VideoGrid } from "@/features/livekit/components/VideoGrid";

function explainDisconnect(reason?: DisconnectReason): string {
  switch (reason) {
    case undefined:
    case DisconnectReason.CLIENT_INITIATED:
      return "";
    case DisconnectReason.DUPLICATE_IDENTITY:
      return "Bạn vừa vào phòng này ở một tab hoặc thiết bị khác.";
    case DisconnectReason.ROOM_DELETED:
      return "Chủ trì đã kết thúc cuộc họp.";
    default:
      return "Mất kết nối với phòng họp. Hãy vào lại.";
  }
}

interface Props {
  call: Call;
  isMini: boolean;
  onEnded: (meetingId: string, message: string) => void;
}

/** The connection to the room, shown in full on the meeting page and small anywhere else. */
export function ActiveCall({ call, isMini, onEnded }: Props) {
  const [message, setMessage] = useState("");
  const floating = useFloatingWindow();

  return (
    <LiveKitRoom
      className="lk-stage"
      serverUrl={call.pass.url}
      token={call.pass.token}
      connect
      audio={call.media.microphone}
      video={call.media.camera}
      options={{
        adaptiveStream: true,
        dynacast: true,
        // automatic gain would turn up a far voice until it is as loud as a near one
        audioCaptureDefaults: call.sameRoom ? { autoGainControl: false } : undefined,
      }}
      onDisconnected={(reason) => onEnded(call.meetingId, explainDisconnect(reason))}
      onError={(e) => setMessage(e.message)}
      onMediaDeviceFailure={() => setMessage("Không dùng được micro hoặc camera. Kiểm tra quyền của trình duyệt.")}
    >
      <FloatingWindowContext.Provider value={floating}>
        {message && <div className="notice warn lk-message" role="alert">{message}</div>}
        <RoomAudioRenderer />
        {isMini ? (
          <MiniCall meetingId={call.meetingId} title={call.title} onError={setMessage} />
        ) : (
          <>
            <VideoGrid />
            <MediaControls onError={setMessage} />
          </>
        )}
        {floating.view && createPortal(
          <div className="pip-call">
            <div className="mini-view"><MiniView /></div>
            <MediaControls onError={setMessage} compact />
          </div>,
          floating.view.document.body,
        )}
      </FloatingWindowContext.Provider>
    </LiveKitRoom>
  );
}
