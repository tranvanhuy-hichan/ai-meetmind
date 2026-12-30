export type Role = "host" | "cohost" | "member";

export type MeetingStatus =
  | "created"
  | "bot_joining"
  | "live"
  | "ended"
  | "processing"
  | "ready"
  | "bot_failed";

export interface User {
  id: string;
  email: string;
  name: string;
  /** Came in through the guest link: one meeting and no account. */
  is_guest?: boolean;
}

export type OrgRole = "owner" | "admin" | "member";

export interface OrgSummary {
  id: string;
  name: string;
  role: OrgRole;
  created_at: string | null;
  member_count: number;
}

export interface OrgMemberInfo {
  user_id: string;
  name: string;
  email: string;
  role: OrgRole;
}

export interface OrgPending {
  id: string;
  email: string;
  role: OrgRole;
  created_at: string | null;
}

export interface OrgDetail extends Omit<OrgSummary, "member_count"> {
  members: OrgMemberInfo[];
  pending: OrgPending[];
}

export interface InviteResult {
  added: string[];
  invited: string[];
  skipped: string[];
  email_failed: string[];
}

export type Platform = "meet" | "zoom" | "livekit";

export interface MeetingSummary {
  id: string;
  org_id: string;
  title: string;
  status: MeetingStatus;
  meet_url: string | null;
  platform: Platform;
  invite_code: string | null;
  scheduled_at: string | null;
  started_at: string | null;
  ended_at: string | null;
  created_at: string | null;
  invite_only: boolean;
  /** LiveKit only: no cameras. */
  audio_only: boolean;
  /** LiveKit only: a microphone is open while its button is held. */
  push_to_talk: boolean;
  same_room: boolean;
  /** Recording, or a LiveKit room with people inside. */
  is_live: boolean;
  /** Where a search found its words, when not in the title. */
  match?: { kind: "transcript" | "minutes"; text: string; speaker: string } | null;
  /** null: a live meeting of your organization that you may join but have not. */
  role: Role | null;
}

export interface Participant {
  user_id: string;
  name: string;
  email: string;
  role: Role;
  display_lang: string | null;
  is_guest?: boolean;
}

export interface DocumentInfo {
  id: string;
  meeting_id: string;
  uploader_id: string;
  name: string;
  mime: string;
  size: number;
  page_count: number;
  allow_download: boolean;
  order_idx: number;
}

export interface Segment {
  id: string;
  meeting_id: string;
  speaker: string;
  start_ms: number;
  end_ms: number;
  text: string;
  lang: string;
  is_final: boolean;
  source: string;
  translation?: string | null;
  /** Wall clock; only sentences transcribed in a LiveKit room have it. */
  spoken_at_ms?: number | null;
}

/** An answer about the meeting and the sentences it was taken from. */
export interface Answer {
  answer: string;
  sources: Segment[];
}

/** Reading position: page (1-based) plus the fraction of that page above the top edge of the view. */
export interface Position {
  doc_id: string;
  page: number;
  y_ratio: number;
  zoom: number;
}

export interface PresenterRef {
  user_id: string;
  name: string;
}

export interface PresenterState extends PresenterRef {
  position: Position | null;
  seq: number;
}

export interface MeetingDetail {
  meeting: MeetingSummary;
  me: { user_id: string; name: string; role: Role; display_lang: string | null };
  participants: Participant[];
  documents: DocumentInfo[];
  presenter: PresenterState | null;
  online: { user_id: string; name: string }[];
  has_minutes: boolean;
}

export interface Decision {
  text: string;
  evidence_segment_id: string | null;
}

export interface ActionItem {
  task: string;
  owner: string;
  due_date: string;
  evidence_segment_id: string | null;
  /** The task that follows this item; missing until the minutes are saved. */
  id?: string;
}

export interface Task {
  id: string;
  meeting_id: string;
  task: string;
  owner: string;
  is_mine: boolean;
  /** As said in the meeting. */
  due_date: string;
  /** The day it stands for, when that is clear. */
  due_on: string | null;
  is_done: boolean;
  can_update: boolean;
}

export interface ListedTask extends Task {
  meeting_title: string;
}

export interface MinutesData {
  summary: string;
  topics: string[];
  decisions: Decision[];
  action_items: ActionItem[];
}

export interface MinutesResponse {
  minutes: MinutesData;
  tasks: Task[];
  status: "draft" | "final";
  updated_at: string | null;
}

export interface Language {
  code: string;
  label: string;
}

export interface ChatMessage {
  id: string;
  user_id: string;
  name: string;
  text: string;
  created_at: string;
}

export interface PollDraft {
  question: string;
  options: string[];
  is_multiple: boolean;
}

export interface Poll {
  id: string;
  question: string;
  options: { text: string; votes: number }[];
  is_multiple: boolean;
  is_open: boolean;
  voter_count: number;
  /** Grows with every change: tells which of two versions is newer. */
  revision: number;
  created_at: string;
  /** Options this reader chose; empty when they have not voted. */
  my_choices: number[];
}

export interface Recording {
  id: string;
  status: "recording" | "saving" | "ready" | "failed";
  started_at: string;
  duration_ms: number;
  size: number;
}
