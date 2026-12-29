import { useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";

/** Walk into a live meeting of your own organization, without a code. */
export function useJoinFromOrg(meetingId: string) {
  const router = useRouter();
  const [isJoining, setIsJoining] = useState(false);
  const [error, setError] = useState("");

  async function join() {
    setIsJoining(true);
    setError("");
    try {
      await api.joinFromOrg(meetingId);
      router.push(`/meetings/${meetingId}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không vào được phiên họp");
      setIsJoining(false);
    }
  }

  return { join, isJoining, error };
}
