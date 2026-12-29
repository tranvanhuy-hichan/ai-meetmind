"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, openMeetingSocket, type MeetingPatch } from "@/lib/api";
import { getToken } from "@/lib/auth";
import type { CaptionUpdate } from "@/features/meetings/components/LiveCaptions";
import type {
  DocumentInfo,
  MeetingDetail,
  MeetingStatus,
  Participant,
  Position,
  PresenterRef,
  Segment,
} from "@/lib/types";

const SPEAKING_MS = 2500;

export type ServerEvent = { type: string } & Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any

/** What other features of the room (chat, polls) need to follow the live socket. */
export interface RoomEvents {
  connected: boolean;
  /** Returns the function that stops listening. */
  onEvent: (listener: (event: ServerEvent) => void) => () => void;
}

function upsert(list: Segment[], seg: Segment): Segment[] {
  if (seg.is_final && !seg.text.trim()) return list.filter((s) => s.id !== seg.id);
  const i = list.findIndex((s) => s.id === seg.id);
  if (i === -1) return [...list, seg];
  const copy = list.slice();
  copy[i] = { ...copy[i], ...seg };
  return copy;
}

function translationMap(segments: Segment[]): Record<string, string> {
  const map: Record<string, string> = {};
  for (const s of segments) if (s.translation) map[s.id] = s.translation;
  return map;
}

/** Everything the meeting room shows: REST snapshot first, then live updates over the socket. */
export function useMeetingRoom(meetingId: string) {
  const [detail, setDetail] = useState<MeetingDetail | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [status, setStatus] = useState<MeetingStatus>("created");
  const [botNote, setBotNote] = useState("");
  const [connected, setConnected] = useState(false);
  const [segments, setSegments] = useState<Segment[]>([]);
  const [translations, setTranslations] = useState<Record<string, string>>({});
  const [liveCaptions, setLiveCaptions] = useState<CaptionUpdate[]>([]);
  const segmentText = useRef(new Map<string, string>());
  useEffect(() => { setLiveCaptions([]); segmentText.current.clear(); }, [meetingId]);
  const [lang, setLangState] = useState<string | null>(null);
  const [participants, setParticipants] = useState<Participant[]>([]);
  const [documents, setDocuments] = useState<DocumentInfo[]>([]);
  const [online, setOnline] = useState<Set<string>>(new Set());
  const [presenter, setPresenter] = useState<PresenterRef | null>(null);
  const [position, setPosition] = useState<{ position: Position; seq: number } | null>(null);
  const [requests, setRequests] = useState<PresenterRef[]>([]);
  const [hands, setHands] = useState<PresenterRef[]>([]); // the speaking queue, first raised first
  const [hasMinutes, setHasMinutes] = useState(false);

  const listeners = useRef(new Set<(event: ServerEvent) => void>());
  const onEvent = useCallback((listener: (event: ServerEvent) => void) => {
    listeners.current.add(listener);
    return () => {
      listeners.current.delete(listener);
    };
  }, []);

  const wsRef = useRef<WebSocket | null>(null);
  const langRef = useRef<string | null>(null);

  // Who is speaking right now: anyone whose caption changed in the last SPEAKING_MS.
  const lastSpoke = useRef(new Map<string, number>());
  const quietTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const [, setQuietTick] = useState(0);
  const markSpeaking = useCallback((name: string) => {
    lastSpoke.current.set(name, Date.now());
    clearTimeout(quietTimer.current);
    quietTimer.current = setTimeout(() => setQuietTick((n) => n + 1), SPEAKING_MS + 100); // re-render once they stop
  }, []);

  const loadTranscript = useCallback(
    async (target: string | null) => {
      const res = await api.transcript(meetingId, target);
      if (langRef.current !== target) return; // reader switched language meanwhile
      setSegments((prev) => [...res.segments, ...prev.filter((s) => !s.is_final && !res.segments.some((saved) => saved.id === s.id))]);
      setTranslations(translationMap(res.segments));
    },
    [meetingId],
  );

  // initial snapshot
  useEffect(() => {
    if (!meetingId) return; // not signed in yet
    let cancelled = false;
    (async () => {
      try {
        const d = await api.getMeeting(meetingId);
        if (cancelled) return;
        langRef.current = d.me.display_lang;
        setDetail(d);
        setStatus(d.meeting.status);
        setParticipants(d.participants);
        setDocuments(d.documents);
        setOnline(new Set(d.online.map((o) => o.user_id)));
        setPresenter(d.presenter ? { user_id: d.presenter.user_id, name: d.presenter.name } : null);
        if (d.presenter?.position) setPosition({ position: d.presenter.position, seq: d.presenter.seq });
        setLangState(d.me.display_lang);
        setHasMinutes(d.has_minutes);
        await loadTranscript(d.me.display_lang);
      } catch (e) {
        if (!cancelled) setError(e instanceof Error ? e.message : "Không mở được phiên họp");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [meetingId, loadTranscript]);

  const loaded = detail !== null;

  // the start and end times are set by the server, so read the meeting again when its status changes
  useEffect(() => {
    if (!loaded) return;
    let cancelled = false;
    const reloadMeeting = async () => {
      try {
        const latest = await api.getMeeting(meetingId);
        if (!cancelled) setDetail((d) => (d ? { ...d, meeting: latest.meeting } : d));
      } catch {
        /* the times are only informative; the socket keeps the status right */
      }
    };
    reloadMeeting();
    return () => {
      cancelled = true;
    };
  }, [status, loaded, meetingId]);

  // live socket with automatic reconnect
  useEffect(() => {
    const token = getToken();
    if (!loaded || !token) return;
    let closed = false;
    let retry = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;

    const handle = (e: ServerEvent) => {
      listeners.current.forEach((listener) => listener(e));
      switch (e.type) {
        case "hello":
          setStatus(e.status);
          setPresenter(e.presenter ? { user_id: e.presenter.user_id, name: e.presenter.name } : null);
          if (e.presenter?.position) setPosition({ position: e.presenter.position, seq: e.presenter.seq });
          setOnline(new Set((e.online as { user_id: string }[]).map((o) => o.user_id)));
          setHands(e.hands);
          break;
        case "hands":
          setHands(e.hands);
          break;
        case "presence":
          setOnline(new Set((e.online as { user_id: string }[]).map((o) => o.user_id)));
          break;
        case "status":
          setStatus(e.status);
          if (e.status !== "live") {
            setLiveCaptions([]);
            lastSpoke.current.clear();
            setSegments((prev) => prev.filter((s) => s.is_final)); // a draft that will never be completed
          }
          if (e.status === "live") setBotNote("");
          break;
        case "bot.waiting":
          setBotNote(e.detail || "Bot đang đứng ở phòng chờ của Meet. Trong cuộc họp, bấm Cho phép (Admit) để bot vào.");
          break;
        case "segment.partial":
        case "segment.final":
          markSpeaking(e.segment.speaker);
          if (segmentText.current.get(e.segment.id) !== e.segment.text) {
            setTranslations((prev) => { const next = { ...prev }; delete next[e.segment.id]; return next; });
          }
          segmentText.current.set(e.segment.id, e.segment.text);
          setSegments((prev) => upsert(prev, e.segment));
          setLiveCaptions((prev) => [...prev.filter((c) => c.segment.id !== e.segment.id),
            { segment: e.segment, receivedAt: Date.now() }].slice(-2));
          break;
        case "segment.translation":
          if (e.source_text && segmentText.current.has(e.segment_id) && segmentText.current.get(e.segment_id) !== e.source_text) break;
          if (e.lang === langRef.current) setTranslations((prev) => ({ ...prev, [e.segment_id]: e.text }));
          break;
        case "participants.changed":
          api.getMeeting(meetingId).then((d) => setParticipants(d.participants)).catch(() => {});
          break;
        case "doc.added":
          setDocuments((prev) => (prev.some((d) => d.id === e.document.id) ? prev : [...prev, e.document]));
          break;
        case "doc.updated":
          setDocuments((prev) => prev.map((d) => (d.id === e.document.id ? e.document : d)));
          break;
        case "doc.removed":
          setDocuments((prev) => prev.filter((d) => d.id !== e.doc_id));
          break;
        case "presenter.changed":
          setPresenter(e.presenter);
          setRequests([]);
          if (!e.presenter) setPosition(null);
          break;
        case "presenter.position":
          setPosition({ position: e.position, seq: e.seq });
          break;
        case "presenter.request":
          setRequests((prev) => (prev.some((r) => r.user_id === e.user_id) ? prev : [...prev, { user_id: e.user_id, name: e.name }]));
          break;
        case "minutes.ready":
          setHasMinutes(true);
          break;
        case "error":
          setNotice(e.message);
          break;
      }
    };

    const connect = () => {
      const ws = openMeetingSocket(meetingId, token);
      wsRef.current = ws;
      ws.onopen = () => {
        setConnected(true);
        if (retry > 0) loadTranscript(langRef.current).catch(() => {}); // fill what was missed while offline
        retry = 0;
      };
      ws.onmessage = (m) => handle(JSON.parse(m.data));
      ws.onclose = (ev) => {
        setConnected(false);
        if (closed || ev.code === 4401) return;
        timer = setTimeout(connect, Math.min(1000 * 2 ** retry++, 10000));
      };
    };
    connect();
    return () => {
      closed = true;
      clearTimeout(timer);
      wsRef.current?.close();
    };
  }, [loaded, meetingId, loadTranscript, markSpeaking]);

  const send = useCallback((msg: Record<string, unknown>) => {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(msg));
  }, []);

  const changeLang = useCallback(
    (next: string | null) => {
      langRef.current = next;
      setLangState(next);
      setTranslations({});
      send({ type: "set_lang", lang: next });
      loadTranscript(next).catch(() => {});
    },
    [send, loadTranscript],
  );

  const refreshParticipants = useCallback(
    () => api.getMeeting(meetingId).then((d) => setParticipants(d.participants)),
    [meetingId],
  );

  const now = Date.now();
  const speaking = [...lastSpoke.current].filter(([, at]) => now - at < SPEAKING_MS).map(([name]) => name);

  return {
    speaking,
    detail,
    error,
    notice,
    clearNotice: () => setNotice(""),
    status,
    botNote,
    connected,
    onEvent,
    segments,
    liveCaptions,
    translations,
    lang,
    changeLang,
    participants,
    refreshParticipants,
    documents,
    online,
    presenter,
    position,
    requests,
    hands,
    raiseHand: () => send({ type: "hand.raise" }),
    lowerHand: (userId: string) => send({ type: "hand.lower", user_id: userId }),
    lowerAllHands: () => send({ type: "hand.lower_all" }),
    dismissRequest: (userId: string) => setRequests((prev) => prev.filter((r) => r.user_id !== userId)),
    hasMinutes,
    updateMeeting: (patch: MeetingPatch) =>
      api.updateMeeting(meetingId, patch).then((m) => setDetail((d) => (d ? { ...d, meeting: m } : d))),
    claim: () => send({ type: "presenter.claim" }),
    release: () => send({ type: "presenter.release" }),
    grant: (userId: string) => send({ type: "presenter.grant", user_id: userId }),
    move: (p: Position) => send({ type: "presenter.move", position: p }),
  };
}
