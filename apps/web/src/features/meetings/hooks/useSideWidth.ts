"use client";

import { useEffect, useState } from "react";

const STORAGE_KEY = "meetmind.sideW";
const DEFAULT_WIDTH = 420;
const MIN_WIDTH = 300;
const MAX_WIDTH = 900;
const MIN_STAGE_WIDTH = 420;
/** Page padding plus half of the divider: the distance from the pointer to the pane. */
const EDGE = 28;

/** Width of the right-hand pane: dragged with the divider, remembered on this device. */
export function useSideWidth() {
  const [width, setWidth] = useState(DEFAULT_WIDTH);

  useEffect(() => {
    try {
      const saved = Number(localStorage.getItem(STORAGE_KEY));
      if (saved >= MIN_WIDTH) setWidth(saved);
    } catch {
      /* storage blocked: keep the default */
    }
  }, []);

  function startResize(e: React.PointerEvent<HTMLDivElement>) {
    e.preventDefault();
    let latest = width;
    document.body.classList.add("resizing");
    const move = (ev: PointerEvent) => {
      const wanted = Math.max(window.innerWidth - ev.clientX - EDGE, MIN_WIDTH);
      latest = Math.round(Math.min(wanted, MAX_WIDTH, window.innerWidth - MIN_STAGE_WIDTH));
      setWidth(latest);
    };
    const up = () => {
      document.body.classList.remove("resizing");
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      try {
        localStorage.setItem(STORAGE_KEY, String(latest));
      } catch {
        /* storage blocked */
      }
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  }

  function resetWidth() {
    setWidth(DEFAULT_WIDTH);
    try {
      localStorage.removeItem(STORAGE_KEY);
    } catch {
      /* storage blocked */
    }
  }

  return { width, startResize, resetWidth };
}
