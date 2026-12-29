"use client";

import { useState } from "react";
import type { Poll } from "@/lib/types";

interface Props {
  poll: Poll;
  onVote: (choices: number[]) => Promise<void>;
  onVoted?: () => void;
}

export function PollBallot({ poll, onVote, onVoted }: Props) {
  const [choices, setChoices] = useState<number[]>(poll.my_choices);
  const [isSending, setIsSending] = useState(false);
  const [error, setError] = useState("");

  function pick(option: number) {
    if (!poll.is_multiple) setChoices([option]);
    else if (choices.includes(option)) setChoices(choices.filter((chosen) => chosen !== option));
    else setChoices([...choices, option]);
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setIsSending(true);
    setError("");
    try {
      await onVote(choices);
      onVoted?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không gửi được phiếu");
    } finally {
      setIsSending(false);
    }
  }

  return (
    <form className="poll-ballot" onSubmit={submit}>
      {poll.options.map((option, i) => (
        <label key={i} className="choice">
          <input type={poll.is_multiple ? "checkbox" : "radio"} name={`poll-${poll.id}`} checked={choices.includes(i)} onChange={() => pick(i)} />
          {option.text}
        </label>
      ))}
      {error && <div className="error" role="alert">{error}</div>}
      <button className="btn sm primary" disabled={isSending || choices.length === 0}>{isSending ? "Đang gửi…" : "Bỏ phiếu"}</button>
    </form>
  );
}
