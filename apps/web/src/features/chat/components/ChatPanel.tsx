"use client";

import { useEffect, useRef, useState } from "react";
import { avatarClass, IconChat, IconSend, initials } from "@/components/ui/Icons";
import { parseTime } from "@/lib/format";
import type { ChatMessage } from "@/lib/types";

const MAX_LENGTH = 2000;
const timeFormat = new Intl.DateTimeFormat("vi-VN", { hour: "2-digit", minute: "2-digit" });

interface Props {
  messages: ChatMessage[];
  meId: string;
  isOver: boolean;
  onSend: (text: string) => Promise<void>;
}

export function ChatPanel({ messages, meId, isOver, onSend }: Props) {
  const list = useRef<HTMLDivElement>(null);

  useEffect(() => {
    list.current?.scrollTo({ top: list.current.scrollHeight });
  }, [messages.length]);

  return (
    <>
      <h2 className="side-title">Trò chuyện</h2>
      <div className="chat-list" ref={list} aria-live="polite">
        {messages.length === 0 && <div className="empty"><IconChat />Chưa có tin nhắn nào.</div>}
        {messages.map((message, i) => (
          <Message key={message.id} message={message} isMine={message.user_id === meId} isFollowUp={messages[i - 1]?.user_id === message.user_id} />
        ))}
      </div>
      {isOver ? <p className="chat-closed">Cuộc họp đã kết thúc.</p> : <Composer onSend={onSend} />}
    </>
  );
}

function Message({ message, isMine, isFollowUp }: { message: ChatMessage; isMine: boolean; isFollowUp: boolean }) {
  return (
    <div className={`chat-message ${isMine ? "mine" : ""} ${isFollowUp ? "follow-up" : ""}`}>
      {!isMine && <span className={`avatar ${avatarClass(message.name)}`} aria-hidden="true">{initials(message.name)}</span>}
      <div className="chat-content">
        {!isFollowUp && (
          <div className="chat-meta">
            {!isMine && <b>{message.name}</b>}
            <time dateTime={message.created_at}>{timeFormat.format(parseTime(message.created_at))}</time>
          </div>
        )}
        <div className="chat-bubble">{message.text}</div>
      </div>
    </div>
  );
}

function Composer({ onSend }: { onSend: Props["onSend"] }) {
  const [text, setText] = useState("");
  const [isSending, setIsSending] = useState(false);
  const [error, setError] = useState("");
  const canSend = text.trim() !== "" && !isSending;

  async function submit() {
    if (!canSend) return;
    setIsSending(true);
    setError("");
    try {
      await onSend(text);
      setText("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không gửi được tin nhắn"); // the text stays, to try again
    } finally {
      setIsSending(false);
    }
  }

  function onKeyDown(e: React.KeyboardEvent) {
    const isTypingVietnamese = e.nativeEvent.isComposing; // Enter then only confirms the word
    if (e.key !== "Enter" || e.shiftKey || isTypingVietnamese) return;
    e.preventDefault();
    submit();
  }

  return (
    <form className="chat-composer" onSubmit={(e) => { e.preventDefault(); submit(); }}>
      {error && <div className="error" role="alert">{error}</div>}
      <textarea
        className="textarea"
        rows={1}
        maxLength={MAX_LENGTH}
        aria-label="Tin nhắn"
        placeholder="Nhắn cho mọi người"
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={onKeyDown}
      />
      <button className="btn primary icon-only" aria-label="Gửi" title="Gửi" disabled={!canSend}><IconSend size={18} /></button>
    </form>
  );
}
