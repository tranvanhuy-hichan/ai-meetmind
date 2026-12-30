"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";

/** Chrome and Edge on a computer: a window of our own that stays above every other one. */
interface DocumentPictureInPicture {
  requestWindow: (options: { width: number; height: number }) => Promise<Window>;
}

declare global {
  interface Window {
    documentPictureInPicture?: DocumentPictureInPicture;
  }
}

const SIZE = { width: 360, height: 300 };

/** The new window starts blank: it gets the styles and the fonts of this one. */
function copyStyles(target: Document) {
  target.documentElement.className = document.documentElement.className;
  target.body.className = document.body.className;
  for (const node of Array.from(document.querySelectorAll('style, link[rel="stylesheet"]'))) {
    target.head.append(node.cloneNode(true));
  }
}

export interface FloatingWindow {
  isSupported: boolean;
  /** The window, while it is open. */
  view: Window | null;
  toggle: () => void;
}

export const FloatingWindowContext = createContext<FloatingWindow>({ isSupported: false, view: null, toggle: () => {} });

export const useFloatingWindowControl = () => useContext(FloatingWindowContext);

export function useFloatingWindow(): FloatingWindow {
  const [view, setView] = useState<Window | null>(null);
  const [isSupported, setIsSupported] = useState(false);
  const openView = useRef<Window | null>(null);
  const wasOpenedByBrowser = useRef(false);

  useEffect(() => setIsSupported(window.documentPictureInPicture !== undefined), []);

  const close = useCallback(() => openView.current?.close(), []);

  const open = useCallback(async () => {
    const api = window.documentPictureInPicture;
    if (api === undefined || openView.current !== null) return;
    const next = await api.requestWindow(SIZE);
    copyStyles(next.document);
    next.addEventListener("pagehide", () => {
      openView.current = null;
      setView(null);
    });
    openView.current = next;
    setView(next);
  }, []);

  // Chrome calls this by itself when the person goes to another tab while microphone or camera is on.
  useEffect(() => {
    if (!isSupported) return;
    const action = "enterpictureinpicture" as MediaSessionAction;
    try {
      navigator.mediaSession.setActionHandler(action, () => {
        wasOpenedByBrowser.current = true;
        open().catch(() => {});
      });
    } catch {
      return; // this browser only opens it from the button
    }
    function onVisible() {
      if (document.visibilityState === "visible" && wasOpenedByBrowser.current) {
        wasOpenedByBrowser.current = false;
        close();
      }
    }
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      document.removeEventListener("visibilitychange", onVisible);
      navigator.mediaSession.setActionHandler(action, null);
    };
  }, [isSupported, open, close]);

  // leaving the room takes the window with it
  useEffect(() => close, [close]);

  const toggle = useCallback(() => {
    if (openView.current !== null) {
      close();
      return;
    }
    wasOpenedByBrowser.current = false;
    open().catch(() => {});
  }, [open, close]);

  return { isSupported, view, toggle };
}
