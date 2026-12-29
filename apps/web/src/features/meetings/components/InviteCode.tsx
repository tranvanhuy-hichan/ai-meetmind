"use client";

import { useState } from "react";
import { IconCheck, IconCopy } from "@/components/ui/Icons";

/** The meeting's join code; click to copy it. */
export function InviteCode({ code }: { code: string }) {
  const [copied, setCopied] = useState(false);

  async function copy() {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard blocked: the code is still visible to copy by hand */
    }
  }

  return (
    <button type="button" className="code-chip" onClick={copy} title="Bấm để chép mã tham gia">
      <span>Mã</span>
      <code className="num">{code}</code>
      {copied ? <IconCheck size={14} /> : <IconCopy size={14} />}
    </button>
  );
}
