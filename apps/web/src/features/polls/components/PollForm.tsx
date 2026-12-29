"use client";

import { useState } from "react";
import { IconClose, IconPlus } from "@/components/ui/Icons";
import type { PollDraft } from "@/lib/types";

const MIN_OPTIONS = 2;
const MAX_OPTIONS = 8;

interface Props {
  onCreate: (draft: PollDraft) => Promise<void>;
  onClose: () => void;
}

export function PollForm({ onCreate, onClose }: Props) {
  const [question, setQuestion] = useState("");
  const [options, setOptions] = useState(["", ""]);
  const [isMultiple, setIsMultiple] = useState(false);
  const [isSending, setIsSending] = useState(false);
  const [error, setError] = useState("");
  const filled = options.filter((option) => option.trim() !== "");
  const canCreate = question.trim() !== "" && filled.length >= MIN_OPTIONS && !isSending;

  function changeOption(index: number, text: string) {
    setOptions(options.map((option, i) => (i === index ? text : option)));
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setIsSending(true);
    setError("");
    try {
      await onCreate({ question, options: filled, is_multiple: isMultiple });
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không tạo được phiếu");
      setIsSending(false);
    }
  }

  return (
    <form className="poll-form" onSubmit={submit}>
      <div className="field">
        <label htmlFor="poll-question">Câu hỏi</label>
        <input id="poll-question" className="input" maxLength={300} value={question} onChange={(e) => setQuestion(e.target.value)} autoFocus />
      </div>
      <fieldset className="field">
        <legend>Phương án</legend>
        {options.map((option, i) => (
          <div key={i} className="poll-option">
            <input className="input" aria-label={`Phương án ${i + 1}`} placeholder={`Phương án ${i + 1}`} maxLength={120} value={option} onChange={(e) => changeOption(i, e.target.value)} />
            {options.length > MIN_OPTIONS && (
              <button type="button" className="btn ghost icon-only" aria-label={`Bỏ phương án ${i + 1}`} onClick={() => setOptions(options.filter((_, j) => j !== i))}><IconClose size={16} /></button>
            )}
          </div>
        ))}
        {options.length < MAX_OPTIONS && (
          <button type="button" className="btn sm ghost" onClick={() => setOptions([...options, ""])}><IconPlus size={16} />Thêm phương án</button>
        )}
      </fieldset>
      <label className="poll-multiple">
        <input type="checkbox" checked={isMultiple} onChange={(e) => setIsMultiple(e.target.checked)} />
        Cho chọn nhiều phương án
      </label>
      {error && <div className="error" role="alert">{error}</div>}
      <div className="poll-actions">
        <button type="button" className="btn sm" onClick={onClose}>Hủy</button>
        <button className="btn sm primary" disabled={!canCreate}>{isSending ? "Đang mở…" : "Mở bỏ phiếu"}</button>
      </div>
    </form>
  );
}
