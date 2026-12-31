"use client";

import { useEffect, useRef, useState } from "react";
import { IconSend, IconSparkles } from "@/components/ui/Icons";
import type { Asked, useQuestions } from "@/features/questions/useQuestions";
import { ClipButton } from "@/features/recordings/clips";
import { clock } from "@/lib/format";

const MAX_LENGTH = 500;
const EXAMPLES = ["Ai nhận việc gì?", "Đã chốt những gì?"];

export function QuestionsPanel({ questions }: { questions: ReturnType<typeof useQuestions> }) {
  const { asked, isAsking, ask } = questions;
  const list = useRef<HTMLDivElement>(null);
  const [text, setText] = useState("");

  useEffect(() => {
    list.current?.scrollTo({ top: list.current.scrollHeight });
  }, [asked]);

  function send(question: string) {
    if (question.trim() === "" || isAsking) return;
    setText("");
    void ask(question.trim());
  }

  return (
    <>
      <h2 className="side-title">Hỏi đáp về cuộc họp</h2>
      <div className="chat-list" ref={list} aria-live="polite">
        {asked.length === 0 && (
          <div className="empty">
            <IconSparkles />
            Hỏi về những gì đã nói trong cuộc họp. Chỉ bạn thấy câu hỏi của mình.
            {EXAMPLES.map((example) => <button key={example} type="button" className="btn sm" onClick={() => send(example)}>{example}</button>)}
          </div>
        )}
        {asked.map((item, i) => <Exchange key={i} item={item} />)}
      </div>
      <form className="chat-composer" onSubmit={(e) => { e.preventDefault(); send(text); }}>
        <input className="input" maxLength={MAX_LENGTH} aria-label="Câu hỏi" placeholder="Hỏi về cuộc họp" value={text} onChange={(e) => setText(e.target.value)} />
        <button className="btn primary icon-only" aria-label="Hỏi" title="Hỏi" disabled={text.trim() === "" || isAsking}><IconSend size={18} /></button>
      </form>
    </>
  );
}

function Exchange({ item }: { item: Asked }) {
  return (
    <div className="qa">
      <p className="qa-question">{item.question}</p>
      {item.error !== "" && <p className="notice warn" role="alert">{item.error}</p>}
      {item.answer === null && item.error === "" && <p className="muted" role="status">Đang tìm trong cuộc họp…</p>}
      {item.answer !== null && (
        <div className="qa-answer">
          <p>{item.answer.answer}</p>
          {item.answer.sources.map((source) => (
            <blockquote key={source.id} className="qa-source">
              <div className="qa-source-head">
                <span className="muted small"><b>{source.speaker}</b> <span className="num">{clock(source.start_ms)}</span></span>
                <ClipButton segment={source} iconOnly />
              </div>
              “{source.text}”
            </blockquote>
          ))}
        </div>
      )}
    </div>
  );
}
