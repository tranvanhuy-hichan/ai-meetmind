"use client";

import { useState } from "react";
import { LiveKitRoom, RoomAudioRenderer } from "@livekit/components-react";
import { DisconnectReason } from "livekit-client";
import { Lobby, type MediaChoice } from "@/features/livekit/components/Lobby";
import { MediaControls } from "@/features/livekit/components/MediaControls";
import { VideoGrid } from "@/features/livekit/components/VideoGrid";
import { api, type VideoPass } from "@/lib/api";

interface Props {
  meetingId: string;
  userName: string;
}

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

/** The LiveKit room of a meeting: first a lobby to choose microphone and camera, then the call itself. */
export function LiveKitStage({ meetingId, userName }: Props) {
  const [pass, setPass] = useState<VideoPass | null>(null);
  const [media, setMedia] = useState<MediaChoice>({ microphone: true, camera: true });
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  async function enter() {
    setBusy(true);
    setMessage("");
    try {
      setPass(await api.videoPass(meetingId));
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "Không vào được phòng họp");
    } finally {
      setBusy(false);
    }
  }

  function backToLobby(reason?: DisconnectReason) {
    setPass(null);
    setMessage(explainDisconnect(reason));
  }

  if (pass === null) {
    return <Lobby userName={userName} media={media} onMedia={setMedia} busy={busy} message={message} onEnter={enter} />;
  }

  return (
    <LiveKitRoom
      className="lk-stage"
      serverUrl={pass.url}
      token={pass.token}
      connect
      audio={media.microphone}
      video={media.camera}
      options={{ adaptiveStream: true, dynacast: true }}
      onDisconnected={backToLobby}
      onError={(e) => setMessage(e.message)}
      onMediaDeviceFailure={() => setMessage("Không dùng được micro hoặc camera. Kiểm tra quyền của trình duyệt.")}
    >
      {message && <div className="notice warn lk-message" role="alert">{message}</div>}
      <VideoGrid />
      <RoomAudioRenderer />
      <MediaControls onError={setMessage} />
    </LiveKitRoom>
  );
}
