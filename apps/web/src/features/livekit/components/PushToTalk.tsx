"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useConnectionState, useLocalParticipant } from "@livekit/components-react";
import { ConnectionState, Track } from "livekit-client";
import { IconMic, IconMicOff } from "@/components/ui/Icons";

// the space bar is a letter there; everywhere else, a focused button included, it means "talk"
const TYPING_PLACES = "input, textarea, select, [contenteditable]";

interface Props {
  compact: boolean;
  onError: (message: string) => void;
}

/** The microphone is open only while this button, or the space bar, is held. */
export function PushToTalk({ compact, onError }: Props) {
  const { localParticipant } = useLocalParticipant();
  const isConnected = useConnectionState() === ConnectionState.Connected;
  const [isReady, setIsReady] = useState(false);
  const [isHeld, setIsHeld] = useState(false);
  const held = useRef(false);

  const setOpen = useCallback(async (open: boolean) => {
    try {
      await localParticipant.setMicrophoneEnabled(open);
    } catch {
      onError("Không dùng được micro. Kiểm tra quyền của trình duyệt.");
    }
  }, [localParticipant, onError]);

  const change = useCallback((next: boolean) => {
    if (held.current === next) return;
    held.current = next;
    setIsHeld(next);
    void setOpen(next);
  }, [setOpen]);

  // The track is published once, already closed, so that the first word of the first press is not lost.
  useEffect(() => {
    if (!isConnected) return;
    async function prepare() {
      if (!localParticipant.getTrackPublication(Track.Source.Microphone)) {
        await setOpen(true);
        await setOpen(false);
      }
      setIsReady(true);
    }
    void prepare();
  }, [isConnected, localParticipant, setOpen]);

  // leaving the page, the window or this button must never leave the microphone open
  useEffect(() => {
    const release = () => change(false);
    window.addEventListener("blur", release);
    return () => {
      window.removeEventListener("blur", release);
      release();
    };
  }, [change]);

  useEffect(() => {
    if (compact || !isReady) return;
    function onKey(event: KeyboardEvent) {
      if (event.code !== "Space" || (event.target as HTMLElement).closest?.(TYPING_PLACES)) return;
      event.preventDefault(); // or the focused button would be clicked as well
      change(event.type === "keydown");
    }
    window.addEventListener("keydown", onKey);
    window.addEventListener("keyup", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("keyup", onKey);
    };
  }, [compact, isReady, change]);

  return (
    <button
      type="button"
      className={`lk-button ptt ${isHeld ? "active" : "off"} ${compact ? "compact" : ""}`}
      aria-pressed={isHeld}
      aria-label="Nhấn giữ để nói"
      title="Nhấn giữ để nói (hoặc giữ phím cách)"
      disabled={!isReady}
      onPointerDown={(event) => {
        event.currentTarget.setPointerCapture(event.pointerId);
        change(true);
      }}
      onPointerUp={() => change(false)}
      onPointerCancel={() => change(false)}
      onLostPointerCapture={() => change(false)}
      onContextMenu={(event) => event.preventDefault()}
    >
      {isHeld ? <IconMic size={20} /> : <IconMicOff size={20} />}
      {!compact && <span>{isHeld ? "Đang nói" : "Giữ để nói"}</span>}
      {!compact && <kbd>Phím cách</kbd>}
    </button>
  );
}
