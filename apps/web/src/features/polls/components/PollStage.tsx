import { PollResults, PollStatus } from "@/features/polls/components/PollResults";
import type { Poll } from "@/lib/types";

/** Results in the large area on the left, newest poll first. */
export function PollStage({ polls }: { polls: Poll[] }) {
  return (
    <section className="poll-stage" aria-label="Kết quả bỏ phiếu" aria-live="polite">
      <div className="poll-cards">
        {polls.map((poll) => (
          <article key={poll.id}>
            <header>
              <h2>{poll.question}</h2>
              <PollStatus poll={poll} />
            </header>
            <PollResults poll={poll} large />
          </article>
        ))}
      </div>
    </section>
  );
}
