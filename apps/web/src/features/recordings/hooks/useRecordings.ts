"use client";

import { useCallback, useEffect, useState } from "react";
import type { RoomEvents } from "@/features/meetings/hooks/useMeetingRoom";
import { api } from "@/lib/api";
import type { Recording } from "@/lib/types";

/** The recordings of one meeting, oldest first; read again whenever the server says they changed. */
export function useRecordings(meetingId: string, room: RoomEvents) {
  const { connected, onEvent } = room;
  const [recordings, setRecordings] = useState<Recording[]>([]);

  const reload = useCallback(() => {
    if (meetingId) api.listRecordings(meetingId).then(setRecordings).catch(() => {});
  }, [meetingId]);

  useEffect(() => onEvent((event) => {
    if (event.type === "recordings.changed") reload();
  }), [onEvent, reload]);

  // also after a reconnect, to fill in what was missed meanwhile
  useEffect(() => {
    if (connected) reload();
  }, [connected, reload]);

  return { recordings, reload };
}
