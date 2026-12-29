"use client";

import { useState } from "react";
import { IconClose } from "@/components/ui/Icons";
import { PollBallot } from "@/features/polls/components/PollBallot";
import type { Poll } from "@/lib/types";

interface Props {
  polls: Poll[];
  onVote: (pollId: string, choices: number[]) => Promise<void>;
}

/** Comes up for everybody while a poll waits for their vote. Closing it only hides it here: the panel still has it. */
export function PollPopup({ polls, onVote }: Props) {
  const [hiddenIds, setHiddenIds] = useState<string[]>([]);
  const waiting = polls.find((poll) => poll.is_open && poll.my_choices.length === 0 && !hiddenIds.includes(poll.id));
  if (!waiting) return null;

  return (
    <aside className="poll-popup" role="dialog" aria-label={`Bỏ phiếu: ${waiting.question}`}>
      <div className="poll-popup-head">
        <h3>{waiting.question}</h3>
        <button className="btn sm ghost icon-only" aria-label="Để sau" title="Để sau" onClick={() => setHiddenIds([...hiddenIds, waiting.id])}><IconClose size={16} /></button>
      </div>
      <PollBallot key={waiting.id} poll={waiting} onVote={(choices) => onVote(waiting.id, choices)} />
    </aside>
  );
}
