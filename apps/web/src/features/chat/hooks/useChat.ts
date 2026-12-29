"use client";

import { useCallback, useEffect, useState } from "react";
import type { RoomEvents } from "@/features/meetings/hooks/useMeetingRoom";
import { api } from "@/lib/api";
import type { ChatMessage } from "@/lib/types";

function merge(current: ChatMessage[], incoming: ChatMessage[]): ChatMessage[] {
  const known = new Set(current.map((message) => message.id));
  const added = incoming.filter((message) => !known.has(message.id));
  if (added.length === 0) return current;
  return [...current, ...added].sort((a, b) => a.created_at.localeCompare(b.created_at));
}

/** Messages of one meeting. `isReading` is whether the chat is on screen; the rest is counted as unread. */
export function useChat(meetingId: string, meId: string, room: RoomEvents, isReading: boolean) {
  const { connected, onEvent } = room;
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [readCount, setReadCount] = useState<number | null>(null);

  useEffect(() => {
    return onEvent((event) => {
      if (event.type === "chat.message") setMessages((current) => merge(current, [event.message]));
    });
  }, [onEvent]);

  // also after a reconnect, to fill in what was missed meanwhile
  useEffect(() => {
    if (!connected || !meetingId) return;
    api.listMessages(meetingId).then((history) => {
      setMessages((current) => merge(current, history));
      setReadCount((count) => count ?? history.length); // what was written before opening the page is not news
    }).catch(() => {});
  }, [connected, meetingId]);

  useEffect(() => {
    if (isReading) setReadCount(messages.length);
  }, [isReading, messages.length]);

  const send = useCallback(async (text: string) => {
    const sent = await api.sendMessage(meetingId, text);
    setMessages((current) => merge(current, [sent]));
  }, [meetingId]);

  const unread = readCount === null ? [] : messages.slice(readCount).filter((message) => message.user_id !== meId);
  return { messages, unreadCount: isReading ? 0 : unread.length, send };
}
