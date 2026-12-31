import { IconChevronRight } from "@/components/ui/Icons";
import { ClipButton } from "@/features/recordings/clips";
import { clock } from "@/lib/format";
import type { Segment } from "@/lib/types";

/** The words a decision or a task was taken from, folded until somebody wants to check them. */
export function Evidence({ segmentId, segments }: { segmentId: string | null; segments: Segment[] }) {
  const source = segments.find((segment) => segment.id === segmentId);
  if (!source) return null;
  return (
    <details className="mn-evidence">
      <summary>
        <IconChevronRight size={14} />{source.speaker} nói lúc <span className="num">{clock(source.start_ms)}</span>
        {/* Playing must not also open or close the quote. */}
        <span onClick={(event) => event.preventDefault()}><ClipButton segment={source} iconOnly /></span>
      </summary>
      <blockquote>“{source.text}”</blockquote>
    </details>
  );
}
