"use client";

import { useEffect, useState } from "react";
import { useTracks } from "@livekit/components-react";
import { Track } from "livekit-client";
import { CameraGrid } from "@/features/livekit/components/CameraGrid";
import { PeopleStrip } from "@/features/livekit/components/PeopleStrip";
import { Tile, tileKey } from "@/features/livekit/components/Tile";

/** Everybody in the room. A pinned tile takes the large area and the others move to a column beside it. */
export function VideoGrid() {
  const cameras = useTracks([{ source: Track.Source.Camera, withPlaceholder: true }], { onlySubscribed: false });
  const screens = useTracks([Track.Source.ScreenShare], { onlySubscribed: false });
  const tiles = [...screens, ...cameras];

  // Somebody else's screen is pinned by itself. `null` means this viewer unpinned everything.
  const sharedScreen = screens.find((track) => !track.participant.isLocal);
  const sharedKey = sharedScreen ? tileKey(sharedScreen) : "";
  const [choice, setChoice] = useState<string | null | undefined>(undefined);
  useEffect(() => {
    if (sharedKey) {
      setChoice(undefined);
    }
  }, [sharedKey]);

  const pinnedKey = choice === undefined ? sharedKey : choice;
  const pinned = tiles.find((track) => tileKey(track) === pinnedKey);

  if (pinned === undefined || tiles.length < 2) {
    return <CameraGrid tracks={tiles} onPin={(track) => setChoice(tileKey(track))} />;
  }
  return (
    <div className="lk-focus">
      <div className="lk-main"><Tile track={pinned} isPinned onPin={() => setChoice(null)} /></div>
      <PeopleStrip tracks={tiles.filter((track) => track !== pinned)} onPin={(track) => setChoice(tileKey(track))} />
    </div>
  );
}
