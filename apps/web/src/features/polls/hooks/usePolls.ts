"use client";

import { useCallback, useEffect, useState } from "react";
import type { RoomEvents } from "@/features/meetings/hooks/useMeetingRoom";
import { api } from "@/lib/api";
import type { Poll, PollDraft } from "@/lib/types";

type IncomingPoll = Omit<Poll, "my_choices"> & { my_choices?: number[] };

/** Live events leave out my own choice and may arrive late: keep the first, drop the second. */
function merge(current: Poll[], incoming: IncomingPoll): Poll[] {
  const known = current.find((poll) => poll.id === incoming.id);
  const isOutdated = known !== undefined && known.revision > incoming.revision;
  const newest = isOutdated ? known : incoming;
  const myChoices = incoming.my_choices ?? known?.my_choices ?? [];
  const others = current.filter((poll) => poll.id !== incoming.id);
  return [...others, { ...newest, my_choices: myChoices }].sort((a, b) => b.created_at.localeCompare(a.created_at));
}

/** Polls of one meeting, newest first, with totals that follow every vote. */
export function usePolls(meetingId: string, room: RoomEvents) {
  const { connected, onEvent } = room;
  const [polls, setPolls] = useState<Poll[]>([]);

  useEffect(() => {
    return onEvent((event) => {
      if (event.type === "poll.changed") setPolls((current) => merge(current, event.poll));
    });
  }, [onEvent]);

  // also after a reconnect, to fill in what was missed meanwhile
  useEffect(() => {
    if (!connected || !meetingId) return;
    api.listPolls(meetingId).then((list) => setPolls((current) => list.reduce(merge, current))).catch(() => {});
  }, [connected, meetingId]);

  const create = useCallback(async (draft: PollDraft) => {
    const created = await api.createPoll(meetingId, draft);
    setPolls((current) => merge(current, created));
  }, [meetingId]);

  const vote = useCallback(async (pollId: string, choices: number[]) => {
    const counted = await api.vote(meetingId, pollId, choices);
    setPolls((current) => merge(current, counted));
  }, [meetingId]);

  const close = useCallback(async (pollId: string) => {
    await api.closePoll(meetingId, pollId); // everybody, this page included, hears about it over the socket
  }, [meetingId]);

  return { polls, create, vote, close };
}
