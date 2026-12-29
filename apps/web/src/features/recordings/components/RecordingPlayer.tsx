"use client";

import { IconBack10, IconForward10, IconPause, IconPlay } from "@/components/ui/Icons";
import { BARS, type useSound } from "@/features/recordings/hooks/useSound";

const JUMP_S = 10;
/** Shown until the real wave is known. */
const FLAT = Array.from({ length: BARS }, () => 0.12);

export function clock(seconds: number): string {
  const total = Math.floor(seconds);
  const two = (n: number) => String(n).padStart(2, "0");
  const minutes = `${two(Math.floor(total / 60) % 60)}:${two(total % 60)}`;
  return total >= 3600 ? `${Math.floor(total / 3600)}:${minutes}` : minutes;
}

/** The wave, which is also where to jump to another moment, and the buttons under it. */
export function RecordingPlayer({ player, seconds }: { player: ReturnType<typeof useSound>; seconds: number }) {
  const { position, isPlaying, isLoading } = player;
  const played = seconds > 0 ? position / seconds : 0;

  return (
    <div className="player">
      <audio ref={player.audio} {...player.events} />
      <div className="wave">
        {(player.wave ?? FLAT).map((level, bar) => (
          <i key={bar} className={bar / BARS < played ? "played" : ""} style={{ height: `${Math.max(8, level * 100)}%` }} />
        ))}
        {/* an invisible slider over the wave: dragging, clicking and the arrow keys all work */}
        <input type="range" aria-label="Vị trí phát" aria-valuetext={clock(position)} min={0} max={seconds} step={0.1} value={position} onChange={(e) => player.seek(Number(e.target.value))} />
      </div>
      <div className="player-times num"><span>{clock(position)}</span><span>{clock(seconds)}</span></div>
      <div className="player-row">
        <button type="button" className="player-jump" aria-label="Lùi 10 giây" title="Lùi 10 giây" onClick={() => player.seek(position - JUMP_S)}><IconBack10 size={20} /></button>
        <button type="button" className="player-play" aria-label={isPlaying ? "Tạm dừng" : "Phát"} aria-busy={isLoading} disabled={isLoading} onClick={player.toggle}>
          {isPlaying ? <IconPause size={26} /> : <IconPlay size={26} />}
        </button>
        <button type="button" className="player-jump" aria-label="Tới 10 giây" title="Tới 10 giây" onClick={() => player.seek(position + JUMP_S)}><IconForward10 size={20} /></button>
        <button type="button" className="player-speed num" title="Tốc độ phát" onClick={player.changeSpeed}>{String(player.speed).replace(".", ",")}×</button>
      </div>
    </div>
  );
}
