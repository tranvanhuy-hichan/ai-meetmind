"use client";

import { useCallback, useState } from "react";
import { useCall } from "@/features/livekit/call/CallProvider";
import { Lobby, type MediaChoice } from "@/features/livekit/components/Lobby";
import { api } from "@/lib/api";

interface Props {
  meetingId: string;
  title: string;
  userName: string;
  audioOnly: boolean;
  pushToTalk: boolean;
  sameRoom: boolean;
}

/** The LiveKit room of a meeting: a lobby to choose microphone and camera, then the place the call is shown in. */
export function LiveKitStage({ meetingId, title, userName, audioOnly, pushToTalk, sameRoom }: Props) {
  const { call, ended, join, setSlot } = useCall();
  const [media, setMedia] = useState<MediaChoice>({ microphone: !pushToTalk, camera: !audioOnly });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const dock = useCallback((element: HTMLDivElement | null) => setSlot(element), [setSlot]);

  async function enter() {
    setBusy(true);
    setError("");
    try {
      join({ meetingId, title, media, audioOnly, pushToTalk, sameRoom, pass: await api.videoPass(meetingId) });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không vào được phòng họp");
    } finally {
      setBusy(false);
    }
  }

  if (call?.meetingId === meetingId) return <div className="call-slot" ref={dock} />;

  const message = error || (ended?.meetingId === meetingId ? ended.message : "");
  return <Lobby userName={userName} audioOnly={audioOnly} pushToTalk={pushToTalk} media={media} onMedia={setMedia} busy={busy} message={message} onEnter={enter} />;
}
