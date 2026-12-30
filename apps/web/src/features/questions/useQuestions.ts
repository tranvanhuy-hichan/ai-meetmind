"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import type { Answer } from "@/lib/types";

export interface Asked {
  question: string;
  answer: Answer | null;
  error: string;
}

/** The questions of one reader about one meeting. Kept only while the page is open. */
export function useQuestions(meetingId: string) {
  const [asked, setAsked] = useState<Asked[]>([]);
  const isAsking = asked.some((item) => item.answer === null && item.error === "");

  async function ask(question: string) {
    const index = asked.length;
    setAsked([...asked, { question, answer: null, error: "" }]);
    const finish = (result: Partial<Asked>) => setAsked((list) => list.map((item, i) => (i === index ? { ...item, ...result } : item)));
    try {
      finish({ answer: await api.askQuestion(meetingId, question) });
    } catch (e) {
      finish({ error: e instanceof Error ? e.message : "Không hỏi được, thử lại sau" });
    }
  }

  return { asked, isAsking, ask };
}
