import { clearToken, getToken, loginUrl } from "./auth";
import type { Answer,
  ChatMessage,
  Poll,
  PollDraft,
  InviteResult,
  ListedTask,
  Language,
  MeetingDetail,
  MeetingSummary,
  Platform,
  MinutesData,
  MinutesResponse,
  OrgDetail,
  OrgSummary,
  Segment,
  User,
  DocumentInfo,
  Recording,
} from "./types";

export const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

async function raw(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (typeof init.body === "string") headers.set("Content-Type", "application/json");
  const resp = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!resp.ok) {
    let message = `Lỗi ${resp.status}`;
    try {
      const body = await resp.json();
      if (typeof body.detail === "string") message = body.detail;
      else if (Array.isArray(body.detail)) message = "Dữ liệu nhập chưa hợp lệ";
    } catch {
      /* body was not JSON */
    }
    if (resp.status === 401 && !path.startsWith("/api/auth/")) {
      clearToken();
      if (typeof window !== "undefined") window.location.href = loginUrl();
    }
    throw new ApiError(resp.status, message);
  }
  return resp;
}

async function json<T>(path: string, init?: RequestInit): Promise<T> {
  return (await raw(path, init)).json() as Promise<T>;
}

const body = (value: unknown): RequestInit => ({ body: JSON.stringify(value) });

export interface AppConfig {
  demo: boolean;
  google_client_id: string | null;
  email_code: boolean;
  meet_rooms: boolean;
  zoom_rooms: boolean;
  livekit: boolean;
}

/** Which platforms MeetMind can create a room on by itself. */
export type Rooms = Record<Platform, boolean>;
export const NO_ROOMS: Rooms = { meet: false, zoom: false, livekit: false };

export function availableRooms(config: AppConfig): Rooms {
  return { meet: config.meet_rooms, zoom: config.zoom_rooms, livekit: config.livekit };
}

/** What the browser needs to enter a LiveKit room. */
export interface VideoPass {
  url: string;
  token: string;
}

export type MeetingState = "all" | "live" | "upcoming" | "ready" | "recent";
export type TaskScope = "mine" | "all";
export type TaskState = "open" | "done";

export interface Page<T> {
  items: T[];
  page: number;
  page_size: number;
  total: number;
}

export interface MeetingPage extends Page<MeetingSummary> {
  counts: Record<MeetingState, number>;
}

/** What the home page shows. */
export type Overview = Record<"live" | "upcoming" | "recent" | "ready", MeetingSummary[]>;

/** Only the fields that are given change. */
export interface MeetingPatch {
  meet_url?: string | null;
  invite_only?: boolean;
  scheduled_at?: string | null;
}

interface NewMeeting {
  org_id: string;
  title: string;
  meet_url: string | null;
  platform: Platform;
  invite_only: boolean;
  audio_only: boolean;
  push_to_talk: boolean;
  same_room: boolean;
  scheduled_at: string | null;
}

/** Empty values are left out of the address. */
function toQuery(params: Record<string, string | number>): string {
  const query = new URLSearchParams();
  for (const [name, value] of Object.entries(params)) {
    if (value !== "") query.set(name, String(value));
  }
  return query.toString();
}

export interface Session {
  token: string;
  user: User;
}

export const api = {
  requestCode: (email: string) =>
    json<{ sent: boolean; dev_code: string | null }>("/api/auth/request-code", { method: "POST", ...body({ email }) }),
  verifyCode: (email: string, code: string, name: string | null) =>
    json<Session>("/api/auth/verify", { method: "POST", ...body({ email, code, name }) }),
  me: () => json<User>("/api/me"),
  updateMe: (name: string) => json<User>("/api/me", { method: "PATCH", ...body({ name }) }),

  listOrgs: () => json<OrgSummary[]>("/api/orgs"),
  createOrg: (name: string) => json<OrgSummary>("/api/orgs", { method: "POST", ...body({ name }) }),
  renameOrg: (id: string, name: string) => json<{ id: string; name: string }>(`/api/orgs/${id}`, { method: "PATCH", ...body({ name }) }),
  getOrg: (id: string) => json<OrgDetail>(`/api/orgs/${id}`),
  inviteToOrg: (id: string, emails: string[], role: string) =>
    json<InviteResult>(`/api/orgs/${id}/invitations`, { method: "POST", ...body({ emails, role }) }),
  revokeOrgInvite: (id: string, invitationId: string) => raw(`/api/orgs/${id}/invitations/${invitationId}`, { method: "DELETE" }),
  setOrgRole: (id: string, userId: string, role: string) =>
    json(`/api/orgs/${id}/members/${userId}`, { method: "PUT", ...body({ role }) }),
  removeOrgMember: (id: string, userId: string) => raw(`/api/orgs/${id}/members/${userId}`, { method: "DELETE" }),
  languages: () => json<Language[]>("/api/languages"),
  config: () => json<AppConfig>("/api/config"),
  googleLogin: (credential: string) => json<Session>("/api/auth/google", { method: "POST", ...body({ credential }) }),

  listMeetings: (params: { org_id: string; state: MeetingState; q: string; page: number; page_size: number }) =>
    json<MeetingPage>(`/api/meetings?${toQuery(params)}`),
  meetingOverview: () => json<Overview>("/api/meetings/overview"),
  listTasks: (params: { scope: TaskScope; state: TaskState; page: number; page_size: number }) =>
    json<Page<ListedTask>>(`/api/tasks?${toQuery(params)}`),
  setTaskDone: (id: string, is_done: boolean) => json(`/api/tasks/${id}`, { method: "PATCH", ...body({ is_done }) }),
  createMeeting: (meeting: NewMeeting) =>
    json<MeetingSummary>("/api/meetings", { method: "POST", ...body(meeting) }),
  inviteToMeeting: (id: string, emails: string[]) =>
    json<InviteResult>(`/api/meetings/${id}/invitations`, { method: "POST", ...body({ emails }) }),
  joinMeeting: (invite_code: string) =>
    json<MeetingSummary>("/api/meetings/join", { method: "POST", ...body({ invite_code }) }),
  joinFromOrg: (id: string) => json<MeetingSummary>(`/api/meetings/${id}/join`, { method: "POST" }),
  getMeeting: (id: string) => json<MeetingDetail>(`/api/meetings/${id}`),
  zoomSdk: (id: string) =>
    json<{
      sdk_key: string;
      signature: string;
      meeting_number: string;
      password: string;
      user_name: string;
      zak: string;
      host: boolean;
      can_host_again: boolean;
    }>(`/api/meetings/${id}/zoom-sdk`),
  videoPass: (id: string) => json<VideoPass>(`/api/meetings/${id}/video-token`, { method: "POST" }),
  listMessages: (id: string) => json<ChatMessage[]>(`/api/meetings/${id}/messages`),
  sendMessage: (id: string, text: string) => json<ChatMessage>(`/api/meetings/${id}/messages`, { method: "POST", ...body({ text }) }),
  listPolls: (id: string) => json<Poll[]>(`/api/meetings/${id}/polls`),
  guestDoor: (code: string) => json<{ title: string }>(`/api/guest/${encodeURIComponent(code)}`),
  knock: (code: string, name: string) => json<{ id: string; secret: string }>(`/api/guest/${encodeURIComponent(code)}/requests`, { method: "POST", ...body({ name }) }),
  guestStatus: (requestId: string, secret: string) =>
    json<{ status: "pending" | "approved" | "rejected"; token: string | null; meeting_id: string | null }>(`/api/guest/requests/${requestId}/status`, { method: "POST", ...body({ secret }) }),
  guests: (id: string) => json<{ code: string | null; waiting: { id: string; name: string }[] }>(`/api/meetings/${id}/guests`),
  openGuestLink: (id: string) => json<{ code: string }>(`/api/meetings/${id}/guests/link`, { method: "POST" }),
  closeGuestLink: (id: string) => raw(`/api/meetings/${id}/guests/link`, { method: "DELETE" }),
  answerGuest: (id: string, requestId: string, approve: boolean) =>
    raw(`/api/meetings/${id}/guests/requests/${requestId}`, { method: "POST", ...body({ approve }) }),
  askQuestion: (id: string, question: string) => json<Answer>(`/api/meetings/${id}/questions`, { method: "POST", ...body({ question }) }),
  createPoll: (id: string, draft: PollDraft) => json<Poll>(`/api/meetings/${id}/polls`, { method: "POST", ...body(draft) }),
  vote: (id: string, pollId: string, choices: number[]) =>
    json<Poll>(`/api/meetings/${id}/polls/${pollId}/vote`, { method: "PUT", ...body({ choices }) }),
  closePoll: (id: string, pollId: string) => raw(`/api/meetings/${id}/polls/${pollId}/close`, { method: "POST" }),
  updateMeeting: (id: string, patch: MeetingPatch) => json<MeetingSummary>(`/api/meetings/${id}`, { method: "PATCH", ...body(patch) }),
  createMeetRoom: (id: string) => json<{ authorize_url: string }>(`/api/meetings/${id}/meet-room`, { method: "POST" }),
  // Zoom only: keep the room and sign in again so the owner can join it as host (lets the bot record)
  zoomHostLogin: (id: string) => json<{ authorize_url: string }>(`/api/meetings/${id}/meet-room?host=true`, { method: "POST" }),
  startMeeting: (id: string) => json(`/api/meetings/${id}/start`, { method: "POST" }),
  endMeeting: (id: string) => json(`/api/meetings/${id}/end`, { method: "POST" }),
  setRole: (id: string, userId: string, role: string) =>
    json(`/api/meetings/${id}/participants/${userId}`, { method: "PUT", ...body({ role }) }),

  uploadDocument: async (meetingId: string, file: File): Promise<DocumentInfo> => {
    const form = new FormData();
    form.append("file", file);
    return json<DocumentInfo>(`/api/meetings/${meetingId}/documents`, { method: "POST", body: form });
  },
  setAllowDownload: (docId: string, allow_download: boolean) =>
    json<DocumentInfo>(`/api/documents/${docId}`, { method: "PATCH", ...body({ allow_download }) }),
  deleteDocument: (docId: string) => raw(`/api/documents/${docId}`, { method: "DELETE" }),
  fetchPdf: async (docId: string): Promise<ArrayBuffer> => (await raw(`/api/documents/${docId}/file`)).arrayBuffer(),
  downloadOriginal: async (docId: string, name: string) => saveBlob(await (await raw(`/api/documents/${docId}/download`)).blob(), name),

  transcript: (id: string, lang: string | null) =>
    json<{ lang: string | null; segments: Segment[] }>(
      `/api/meetings/${id}/transcript${lang ? `?lang=${encodeURIComponent(lang)}` : ""}`,
    ),

  getMinutes: (id: string) => json<MinutesResponse | null>(`/api/meetings/${id}/minutes`),
  generateMinutes: (id: string) => json<MinutesResponse>(`/api/meetings/${id}/minutes/generate`, { method: "POST" }),
  saveMinutes: (id: string, minutes: MinutesData, status: "draft" | "final") =>
    json<MinutesResponse>(`/api/meetings/${id}/minutes`, { method: "PUT", ...body({ minutes, status }) }),
  exportMinutes: async (id: string, format: "docx" | "md", title: string) =>
    saveBlob(await (await raw(`/api/meetings/${id}/minutes/export?format=${format}`)).blob(), `Bien-ban-${title}.${format}`),
  listRecordings: (id: string) => json<Recording[]>(`/api/meetings/${id}/recordings`),
  startRecording: (id: string) => json<Recording>(`/api/meetings/${id}/recordings`, { method: "POST" }),
  stopRecording: (id: string) => raw(`/api/meetings/${id}/recordings/stop`, { method: "POST" }),
  deleteRecording: (recordingId: string) => raw(`/api/recordings/${recordingId}`, { method: "DELETE" }),
  fetchRecording: async (recordingId: string): Promise<Blob> => (await raw(`/api/recordings/${recordingId}/file`)).blob(),
};

export function saveBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

/** The token travels as a subprotocol: in the address it would be written to the logs of every server on the way. */
export function openMeetingSocket(meetingId: string, token: string): WebSocket {
  return new WebSocket(`${API_BASE.replace(/^http/, "ws")}/ws/meetings/${meetingId}`, ["meetmind", token]);
}
