"use client";

import { useState } from "react";
import { IconExpand, IconPlus, IconPoll } from "@/components/ui/Icons";
import { PollBallot } from "@/features/polls/components/PollBallot";
import { PollForm } from "@/features/polls/components/PollForm";
import { PollResults, PollStatus } from "@/features/polls/components/PollResults";
import type { Poll, PollDraft } from "@/lib/types";

interface Props {
  polls: Poll[];
  canManage: boolean;
  isOver: boolean;
  onCreate: (draft: PollDraft) => Promise<void>;
  onVote: (pollId: string, choices: number[]) => Promise<void>;
  onClosePoll: (pollId: string) => void;
  onShowOnStage: () => void;
}

/** Side panel: hosts ask, everybody votes, totals show after voting. */
export function PollPanel({ polls, canManage, isOver, onCreate, onVote, onClosePoll, onShowOnStage }: Props) {
  const [isCreating, setIsCreating] = useState(false);
  const canCreate = canManage && !isOver;

  return (
    <>
      <div className="side-title">
        <h2>Bỏ phiếu</h2>
        {polls.length > 0 && (
          <button className="btn sm ghost desktop-only" title="Xem kết quả ở vùng lớn bên trái" onClick={onShowOnStage}><IconExpand size={16} />Xem lớn</button>
        )}
        {canCreate && !isCreating && (
          <button className="btn sm soft" onClick={() => setIsCreating(true)}><IconPlus size={16} />Tạo</button>
        )}
      </div>
      <div className="poll-list">
        {isCreating && canCreate && <PollForm onCreate={onCreate} onClose={() => setIsCreating(false)} />}
        {polls.length === 0 && !isCreating && (
          <div className="empty"><IconPoll />{canCreate ? "Tạo một câu hỏi để mọi người cùng bỏ phiếu." : "Chưa có phiếu nào."}</div>
        )}
        {polls.map((poll) => (
          <PollCard key={poll.id} poll={poll} canVote={poll.is_open && !isOver} canClose={canCreate && poll.is_open} onVote={onVote} onClosePoll={onClosePoll} />
        ))}
      </div>
    </>
  );
}

interface CardProps {
  poll: Poll;
  canVote: boolean;
  canClose: boolean;
  onVote: Props["onVote"];
  onClosePoll: Props["onClosePoll"];
}

function PollCard({ poll, canVote, canClose, onVote, onClosePoll }: CardProps) {
  const [isChanging, setIsChanging] = useState(false);
  const hasVoted = poll.my_choices.length > 0;
  const showBallot = canVote && (!hasVoted || isChanging);

  return (
    <article className="poll-card">
      <h3>{poll.question}</h3>
      <PollStatus poll={poll} />
      {showBallot ? (
        <PollBallot poll={poll} onVote={(choices) => onVote(poll.id, choices)} onVoted={() => setIsChanging(false)} />
      ) : (
        <PollResults poll={poll} />
      )}
      {((canVote && hasVoted && !isChanging) || canClose) && (
        <div className="poll-actions">
          {canVote && hasVoted && !isChanging && <button className="btn sm ghost" onClick={() => setIsChanging(true)}>Đổi phiếu</button>}
          {canClose && <button className="btn sm" onClick={() => onClosePoll(poll.id)}>Đóng phiếu</button>}
        </div>
      )}
    </article>
  );
}
