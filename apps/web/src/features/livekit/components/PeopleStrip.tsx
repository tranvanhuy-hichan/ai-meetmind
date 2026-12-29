"use client";

import { useRef } from "react";
import { usePagination, type TrackReferenceOrPlaceholder } from "@livekit/components-react";
import { Tile, tileKey } from "@/features/livekit/components/Tile";
import { stripCapacity } from "@/features/livekit/gridLayout";
import { useElementSize } from "@/features/livekit/useElementSize";

interface Props {
  tracks: TrackReferenceOrPlaceholder[];
  onPin: (track: TrackReferenceOrPlaceholder) => void;
}

/** Everybody else, small. Only as many as fit are shown, speakers first; "+N" steps through the rest. */
export function PeopleStrip({ tracks: all, onPin }: Props) {
  const area = useRef<HTMLDivElement>(null);
  const capacity = stripCapacity(useElementSize(area));
  const hasMore = all.length > capacity;
  // the "+N" button takes one place itself
  const perPage = hasMore ? capacity - 1 : capacity;
  const { tracks, currentPage, totalPageCount, nextPage, setPage } = usePagination(perPage, all);
  const hidden = all.length - tracks.length;

  function showOthers() {
    if (currentPage < totalPageCount) {
      nextPage();
      return;
    }
    setPage(1);
  }

  return (
    <div className="lk-strip" ref={area}>
      {tracks.map((track) => <Tile key={tileKey(track)} track={track} onPin={() => onPin(track)} />)}
      {hasMore && (
        <button type="button" className="lk-tile lk-more-people" onClick={showOthers} aria-label={`Xem ${hidden} người khác`} title="Xem người khác">
          +{hidden}
        </button>
      )}
    </div>
  );
}
