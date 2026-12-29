import type { Poll } from "@/lib/types";

/**
 * Totals of a poll: each option is a row filled up to its share. `large` is for the stage, read from a distance.
 * It never shows what this person chose: the page may be on a shared screen.
 */
export function PollResults({ poll, large = false }: { poll: Poll; large?: boolean }) {
  const mostVotes = Math.max(...poll.options.map((option) => option.votes));
  return (
    <ul className={`poll-results ${large ? "large" : ""}`}>
      {poll.options.map((option, i) => {
        const percent = poll.voter_count === 0 ? 0 : Math.round((option.votes / poll.voter_count) * 100);
        const isLeading = option.votes > 0 && option.votes === mostVotes;
        return (
          <li key={i} className={isLeading ? "leading" : ""}>
            <div className="poll-fill" style={{ transform: `scaleX(${percent / 100})` }} />
            <span className="poll-text">{option.text}</span>
            <span className="poll-votes num">{option.votes} phiếu</span>
            <strong className="poll-percent num">{percent}%</strong>
          </li>
        );
      })}
    </ul>
  );
}

export function PollStatus({ poll }: { poll: Poll }) {
  return (
    <span className="poll-status">
      <span className={`tag ${poll.is_open ? "accent" : ""}`}>{poll.is_open ? "Đang mở" : "Đã đóng"}</span>
      <span className="num">{poll.voter_count} người đã bỏ phiếu</span>
    </span>
  );
}
