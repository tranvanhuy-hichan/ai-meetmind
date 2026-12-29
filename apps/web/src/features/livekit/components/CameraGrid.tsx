"use client";

import { useRef, type CSSProperties } from "react";
import { usePagination, useSwipe, type TrackReferenceOrPlaceholder } from "@livekit/components-react";
import { IconChevronLeft, IconChevronRight } from "@/components/ui/Icons";
import { Tile, tileKey } from "@/features/livekit/components/Tile";
import { gridShape, tilesPerPage } from "@/features/livekit/gridLayout";
import { useElementSize } from "@/features/livekit/useElementSize";

interface Props {
  tracks: TrackReferenceOrPlaceholder[];
  onPin: (track: TrackReferenceOrPlaceholder) => void;
}

/** Everybody's picture, in pages once they no longer fit. Whoever speaks is brought to the page in view. */
export function CameraGrid({ tracks: all, onPin }: Props) {
  const area = useRef<HTMLDivElement>(null);
  const size = useElementSize(area);

  const perPage = tilesPerPage(size);
  const { tracks, currentPage, totalPageCount, nextPage, prevPage } = usePagination(perPage, all);
  useSwipe(area, { onLeftSwipe: nextPage, onRightSwipe: prevPage });
  /* the shape follows a full page, so tiles keep their size on the last one */
  const { columns, rows } = gridShape(Math.min(all.length, perPage), size);
  const shape = { "--columns": columns, "--rows": rows } as CSSProperties;

  return (
    <div className={`lk-cameras ${all.length > 1 ? "many" : ""}`}>
      {totalPageCount > 1 && (
        <div className="lk-pages">
          <button type="button" onClick={prevPage} disabled={currentPage === 1} aria-label="Trang người trước"><IconChevronLeft size={16} /></button>
          <span>{currentPage}/{totalPageCount}</span>
          <button type="button" onClick={nextPage} disabled={currentPage === totalPageCount} aria-label="Trang người sau"><IconChevronRight size={16} /></button>
        </div>
      )}
      <div className="lk-grid" ref={area} style={shape}>
        {tracks.map((track) => <Tile key={tileKey(track)} track={track} onPin={all.length > 1 ? () => onPin(track) : undefined} />)}
      </div>
    </div>
  );
}
