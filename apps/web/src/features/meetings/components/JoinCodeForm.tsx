"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { IconKeyboard } from "@/components/ui/Icons";
import { api } from "@/lib/api";

/** Join a meeting with the code given by its host. `compact` is the version in the top bar. */
export function JoinCodeForm({ compact = false }: { compact?: boolean }) {
  const router = useRouter();
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const meeting = await api.joinMeeting(code.trim());
      setCode("");
      router.push(`/meetings/${meeting.id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không tham gia được");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className={compact ? "join nav" : "join"} onSubmit={submit}>
      <IconKeyboard />
      <input
        value={code}
        placeholder="Nhập mã tham gia"
        aria-label="Mã tham gia phiên họp"
        autoComplete="off"
        onChange={(e) => {
          setCode(e.target.value.toUpperCase());
          setError("");
        }}
      />
      <button className="btn primary" disabled={busy || !code.trim()}>Vào</button>
      {error && <div className="join-error error" role="alert">{error}</div>}
    </form>
  );
}
