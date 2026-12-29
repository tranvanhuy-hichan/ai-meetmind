import { useCallback, useEffect, useRef, useState } from "react";

const REFRESH_MS = 15_000;

interface Polled<T> {
  /** null while the first answer for this key is on its way. */
  data: T | null;
  error: string;
  reload: () => void;
}

/**
 * Data that keeps itself up to date while the page is in view.
 * `key` names what is asked for: another key starts over, and null waits (not signed in yet).
 */
export function usePolled<T>(key: string | null, load: () => Promise<T>): Polled<T> {
  const [state, setState] = useState<{ key: string | null; data: T | null; error: string }>({ key, data: null, error: "" });
  const loadRef = useRef(load);
  loadRef.current = load;
  const keyRef = useRef(key);
  keyRef.current = key;
  const shown = useRef("");

  const refresh = useCallback(async () => {
    const asked = keyRef.current;
    if (asked === null) return;
    try {
      const latest = await loadRef.current();
      const received = `${asked} ${JSON.stringify(latest)}`;
      if (keyRef.current !== asked || received === shown.current) return; // the same answer must not redraw the page
      shown.current = received;
      setState({ key: asked, data: latest, error: "" });
    } catch (e) {
      if (keyRef.current !== asked) return;
      const error = e instanceof Error ? e.message : "Không tải được dữ liệu";
      setState((current) => (current.key === asked && current.data !== null ? current : { key: asked, data: null, error })); // a failed refresh keeps what is on screen
    }
  }, []);

  useEffect(() => {
    if (key === null) return;
    shown.current = "";
    const refreshInView = () => {
      if (!document.hidden) refresh();
    };
    refresh();
    const timer = setInterval(refreshInView, REFRESH_MS);
    document.addEventListener("visibilitychange", refreshInView);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", refreshInView);
    };
  }, [key, refresh]);

  const isCurrent = state.key === key;
  return { data: isCurrent ? state.data : null, error: isCurrent ? state.error : "", reload: refresh };
}
