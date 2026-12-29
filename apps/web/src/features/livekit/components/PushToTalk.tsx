"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useConnectionState, useLocalParticipant } from "@livekit/components-react";
import { ConnectionState, Track } from "livekit-client";
import { IconMic, IconMicOff } from "@/components/ui/Icons";

// the space bar is a letter there; everywhere else, a focused button included, it means "talk"
const TYPING_PLACES = "input, textarea, select, [contenteditable]";
/* two short presses this close together keep the microphone open, and two more close it */
const SHORT_PRESS_MS = 250;
const DOUBLE_PRESS_MS = 450;

interface Props {
  compact: boolean;
  onError: (message: string) => void;
}

/** The microphone is open while this button, or the space bar, is held. A double press keeps it open. */
export function PushToTalk({ compact, onError }: Props) {
  const { localParticipant } = useLocalParticipant();
  const isConnected = useConnectionState() === ConnectionState.Connected;
  const [isReady, setIsReady] = useState(false);
  const [isHeld, setIsHeld] = useState(false);
  const held = useRef(false);
  // the corner window and the full bar are two buttons: an open microphone tells the new one it was kept open
  const [isLocked, setIsLocked] = useState(() => localParticipant.isMicrophoneEnabled);
  const locked = useRef(isLocked);
  const pressedAt = useRef(0);
  const lastShortPressAt = useRef(0);

  const setOpen = useCallback(async (open: boolean) => {
    try {
      await localParticipant.setMicrophoneEnabled(open);
    } catch {
      onError("Không dùng được micro. Kiểm tra quyền của trình duyệt.");
    }
  }, [localParticipant, onError]);

  const press = useCallback(() => {
    if (held.current) return;
    held.current = true;
    pressedAt.current = Date.now();
    setIsHeld(true);
    if (!locked.current) void setOpen(true);
  }, [setOpen]);

  /** Lets go without counting as a press: the window lost focus, or the touch was taken over. */
  const cancel = useCallback(() => {
    if (!held.current) return;
    held.current = false;
    setIsHeld(false);
    if (!locked.current) void setOpen(false);
  }, [setOpen]);

  const release = useCallback(() => {
    if (!held.current) return;
    const now = Date.now();
    const isShort = now - pressedAt.current < SHORT_PRESS_MS;
    const isDouble = isShort && now - lastShortPressAt.current < DOUBLE_PRESS_MS;
    lastShortPressAt.current = isShort && !isDouble ? now : 0;
    if (isDouble) {
      locked.current = !locked.current;
      setIsLocked(locked.current);
    }
    cancel();
  }, [cancel]);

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

  // leaving the page, the window or this button must never leave a held microphone open
  useEffect(() => {
    window.addEventListener("blur", cancel);
    return () => {
      window.removeEventListener("blur", cancel);
      cancel();
    };
  }, [cancel]);

  useEffect(() => {
    if (compact || !isReady) return;
    function onKey(event: KeyboardEvent) {
      if (event.code !== "Space" || (event.target as HTMLElement).closest?.(TYPING_PLACES)) return;
      event.preventDefault(); // or the focused button would be clicked as well
      if (event.type === "keyup") release();
      else if (!event.repeat) press();
    }
    window.addEventListener("keydown", onKey);
    window.addEventListener("keyup", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("keyup", onKey);
    };
  }, [compact, isReady, press, release]);

  const isOpen = isHeld || isLocked;
  const label = isLocked ? "Đang luôn nói. Nhấn đúp để tắt" : "Nhấn giữ để nói, nhấn đúp để luôn nói";
  let text = "Giữ để nói";
  if (isHeld) text = "Đang nói";
  if (isLocked) text = "Luôn nói";

  return (
    <button
      type="button"
      className={`lk-button ptt ${isOpen ? "active" : "off"} ${compact ? "compact" : ""}`}
      aria-pressed={isOpen}
      aria-label={label}
      title={`${label} (nút này hoặc phím cách)`}
      disabled={!isReady}
      onPointerDown={(event) => {
        event.currentTarget.setPointerCapture(event.pointerId);
        press();
      }}
      onPointerUp={release}
      onPointerCancel={cancel}
      onLostPointerCapture={cancel}
      onContextMenu={(event) => event.preventDefault()}
    >
      {isOpen ? <IconMic size={20} /> : <IconMicOff size={20} />}
      {!compact && <span>{text}</span>}
    </button>
  );
}
