"use client";

import { useEffect, useRef, useState, type RefObject } from "react";
import { api } from "@/lib/api";

export const BARS = 96;
/** Drawing the wave means unpacking the whole file in memory: not worth it for very long meetings. */
const WAVE_LIMIT_MS = 2 * 60 * 60 * 1000;
const WAVE_RATE = 8000;

export interface Sound {
  blob: Blob;
  url: string;
}

/** How loud each slice of the recording is, from 0 to 1. */
async function loudness(blob: Blob): Promise<number[]> {
  const context = new OfflineAudioContext(1, 1, WAVE_RATE);
  const samples = (await context.decodeAudioData(await blob.arrayBuffer())).getChannelData(0);
  const size = Math.max(1, Math.floor(samples.length / BARS));
  const levels = Array.from({ length: BARS }, (_, bar) => {
    let sum = 0;
    for (let i = bar * size; i < Math.min((bar + 1) * size, samples.length); i++) sum += samples[i] * samples[i];
    return Math.sqrt(sum / size);
  });
  const loudest = Math.max(...levels, 0.001);
  return levels.map((level) => level / loudest);
}

export interface Player {
  audio: RefObject<HTMLAudioElement>;
  sound: Sound | null;
  wave: number[] | null;
  isPlaying: boolean;
  isLoading: boolean;
  position: number;
  speed: number;
  error: string;
}

const SPEEDS = [1, 1.25, 1.5, 2];

/** Playing one recording. The file is fetched when first needed: a player cannot send the sign-in token itself. */
export function useSound(recordingId: string, durationMs: number) {
  const audio = useRef<HTMLAudioElement>(null);
  const [sound, setSound] = useState<Sound | null>(null);
  const [wave, setWave] = useState<number[] | null>(null);
  const [isPlaying, setPlaying] = useState(false);
  const [isLoading, setLoading] = useState(false);
  const [position, setPosition] = useState(0);
  const [speed, setSpeed] = useState(1);
  const [error, setError] = useState("");

  useEffect(() => () => { if (sound) URL.revokeObjectURL(sound.url); }, [sound]);

  async function load(): Promise<Sound | null> {
    if (sound) return sound;
    setLoading(true);
    setError("");
    try {
      const blob = await api.fetchRecording(recordingId);
      const next = { blob, url: URL.createObjectURL(blob) };
      setSound(next);
      if (durationMs <= WAVE_LIMIT_MS) loudness(blob).then(setWave).catch(() => {});
      return next;
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không tải được bản ghi");
      return null;
    } finally {
      setLoading(false);
    }
  }

  async function toggle() {
    const element = audio.current;
    if (!element) return;
    if (isPlaying) return element.pause();
    const loaded = await load();
    if (!loaded) return;
    if (!element.src) element.src = loaded.url;
    element.currentTime = position;
    element.playbackRate = speed;
    element.play().catch(() => setError("Trình duyệt không phát được bản ghi này"));
  }

  function seek(seconds: number) {
    const next = Math.min(Math.max(seconds, 0), durationMs / 1000);
    setPosition(next);
    if (audio.current?.src) audio.current.currentTime = next;
  }

  function changeSpeed() {
    const next = SPEEDS[(SPEEDS.indexOf(speed) + 1) % SPEEDS.length];
    setSpeed(next);
    if (audio.current) audio.current.playbackRate = next;
  }

  const events = {
    onPlay: () => setPlaying(true),
    onPause: () => setPlaying(false),
    onTimeUpdate: () => setPosition(audio.current?.currentTime ?? 0),
  };
  return { audio, sound, wave, isPlaying, isLoading, position, speed, error, events, load, toggle, seek, changeSpeed };
}
