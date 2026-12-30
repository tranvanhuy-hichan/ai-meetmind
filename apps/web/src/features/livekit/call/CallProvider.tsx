"use client";

import dynamic from "next/dynamic";
import { createContext, useCallback, useContext, useEffect, useLayoutEffect, useMemo, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import type { MediaChoice } from "@/features/livekit/components/Lobby";
import type { VideoPass } from "@/lib/api";
import { useAuth } from "@/lib/auth";

// the media library is large and needs a browser: loaded only once somebody is in a call
const ActiveCall = dynamic(() => import("@/features/livekit/call/ActiveCall").then((m) => m.ActiveCall), { ssr: false });

export interface Call {
  meetingId: string;
  title: string;
  pass: VideoPass;
  media: MediaChoice;
  audioOnly: boolean;
  pushToTalk: boolean;
  sameRoom: boolean;
}

interface CallState {
  call: Call | null;
  /** Why the last call ended, shown in the lobby of that meeting. */
  ended: { meetingId: string; message: string } | null;
  join: (call: Call) => void;
  hangUp: (meetingId: string, message: string) => void;
  /** Where on the page the call belongs; with no place for it, it floats in a corner. */
  setSlot: (slot: HTMLElement | null) => void;
  /** A place in the bar over the video, where the meeting page puts the buttons of the host. */
  barSlot: HTMLElement | null;
  setBarSlot: (slot: HTMLElement | null) => void;
}

const CallContext = createContext<CallState | null>(null);

export function useCall(): CallState {
  const state = useContext(CallContext);
  if (!state) throw new Error("useCall needs a CallProvider above it");
  return state;
}

/** Holds the call above the pages, so that going to another page does not end it. */
export function CallProvider({ children }: { children: ReactNode }) {
  const { user, loadingUser } = useAuth();
  const [call, setCall] = useState<Call | null>(null);
  const [ended, setEnded] = useState<CallState["ended"]>(null);
  const [slot, setSlot] = useState<HTMLElement | null>(null);
  const [host, setHost] = useState<HTMLDivElement | null>(null);
  const [barSlot, setBarSlot] = useState<HTMLElement | null>(null);

  useEffect(() => setHost(document.createElement("div")), []);

  // The one element that holds the call is moved between the page and the corner: moving it, unlike
  // rendering it again somewhere else, keeps the connection and the videos.
  useLayoutEffect(() => {
    if (!host || !call) return;
    host.className = slot ? "call-docked" : "call-mini";
    (slot ?? document.body).appendChild(host);
    return () => host.remove();
  }, [host, slot, call]);

  useEffect(() => {
    if (!loadingUser && !user) setCall(null);
  }, [loadingUser, user]);

  const join = useCallback((next: Call) => {
    setEnded(null);
    setCall(next);
  }, []);
  const hangUp = useCallback((meetingId: string, message: string) => {
    setEnded({ meetingId, message });
    setCall((current) => (current?.meetingId === meetingId ? null : current));
  }, []);

  const state = useMemo(() => ({ call, ended, join, hangUp, setSlot, barSlot, setBarSlot }), [call, ended, join, hangUp, barSlot]);

  return (
    <CallContext.Provider value={state}>
      {children}
      {host && call && createPortal(<ActiveCall key={call.meetingId} call={call} isMini={!slot} onEnded={hangUp} />, host)}
    </CallContext.Provider>
  );
}
