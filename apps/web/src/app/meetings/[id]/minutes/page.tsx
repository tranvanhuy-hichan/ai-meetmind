import { redirect } from "next/navigation";

/** The minutes are part of the meeting room now; links made before still work. */
export default function MinutesPage({ params }: { params: { id: string } }) {
  redirect(`/meetings/${params.id}`);
}
