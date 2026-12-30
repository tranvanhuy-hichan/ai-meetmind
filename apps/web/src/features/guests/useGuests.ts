"use client";

import { useCallback, useEffect, useState } from "react";
import type { RoomEvents } from "@/features/meetings/hooks/useMeetingRoom";
import { api } from "@/lib/api";

interface Guests {
  code: string | null;
  waiting: { id: string; name: string }[];
}

const NONE: Guests = { code: null, waiting: [] };

/** The guest link of a meeting and who waits behind it, for those who may let them in. */
export function useGuests(meetingId: string, room: RoomEvents, isEnabled: boolean) {
  const { connected, onEvent } = room;
  const [guests, setGuests] = useState<Guests>(NONE);
  const [error, setError] = useState("");

  const reload = useCallback(() => {
    if (isEnabled) api.guests(meetingId).then(setGuests).catch(() => {});
  }, [meetingId, isEnabled]);

  useEffect(() => onEvent((event) => {
    if (event.type === "guests.changed") reload();
  }), [onEvent, reload]);

  useEffect(() => {
    if (connected) reload();
  }, [connected, reload]);

  const run = useCallback(async (action: () => Promise<unknown>) => {
    setError("");
    try {
      await action();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Thao tác không thành công");
    }
    reload();
  }, [reload]);

  return {
    ...(isEnabled ? guests : NONE),
    error,
    openLink: () => run(() => api.openGuestLink(meetingId)),
    closeLink: () => run(() => api.closeGuestLink(meetingId)),
    answer: (requestId: string, approve: boolean) => run(() => api.answerGuest(meetingId, requestId, approve)),
  };
}
