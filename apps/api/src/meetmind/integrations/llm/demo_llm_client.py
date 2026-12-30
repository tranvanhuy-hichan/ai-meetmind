from __future__ import annotations

import json
import re
from typing import Any

_LINE = re.compile(r"^\[(?P<id>[^\]]+)\] (?P<speaker>[^:]+): (?P<text>.*)$")
_DATE = re.compile(r"(?:trước|đến)\s+ngày\s+(\d{1,2}/\d{1,2})|\bby\s+(\d{1,2}/\d{1,2})", re.IGNORECASE)
_OWNER = re.compile(r"\b(em|tôi|mình|I)\b.*\b(phụ trách|sẽ|will)\b", re.IGNORECASE)
_DECISION = re.compile(r"^(chốt|thống nhất|quyết định)\b[^:]*:\s*", re.IGNORECASE)
_TOPIC = re.compile(r"(?:họp về|bàn về|thảo luận về)\s+(.+?)[.?!]?$", re.IGNORECASE)


class DemoLLM:
    async def complete_text(self, prompt_id: str, variables: dict[str, Any]) -> str:
        return str(variables.get("text", ""))

    async def complete_json(self, prompt_id: str, variables: dict[str, Any], schema: dict) -> dict:
        if prompt_id == "answer_check":
            return {"answered": True}
        if prompt_id == "answer":
            return self._answer(variables["question"], variables["transcript"])
        if prompt_id == "minutes_reduce":
            return self._merge(variables["partials"])
        return self._minutes(variables["transcript"])

    def _answer(self, question: str, transcript: str) -> dict:
        wanted_words = _words(question)

        best_line = None
        best_count = 0
        for line in _parse_transcript(transcript):
            shared_count = len(wanted_words & _words(line["text"]))
            if shared_count > best_count:
                best_line = line
                best_count = shared_count

        if best_line is None:
            return {"answer": "", "evidence": []}
        answer = f"(Bản demo) {best_line['speaker']}: {best_line['text']}"
        return {"answer": answer, "evidence": [best_line["id"]]}

    def _minutes(self, transcript: str) -> dict:
        lines = _parse_transcript(transcript)
        speakers = list(dict.fromkeys(line["speaker"] for line in lines))
        topics = []
        decisions = []
        actions = []
        for line in lines:
            text = line["text"]
            topic_match = _TOPIC.search(text)
            if topic_match is not None:
                topics.append(topic_match.group(1).strip())

            if _DECISION.match(text):
                decision_text = _DECISION.sub("", text).strip()
                decisions.append({"text": decision_text, "evidence_segment_id": line["id"]})
                continue

            action = self._action_item(line)
            if action is not None:
                actions.append(action)

        summary = (
            f"(Bản demo, không dùng mô hình ngôn ngữ) Cuộc họp có {len(lines)} lượt phát biểu "
            f"của {len(speakers)} người: {', '.join(speakers)}."
        )
        return {"summary": summary, "topics": topics, "decisions": decisions, "action_items": actions}

    @staticmethod
    def _action_item(line: dict) -> dict | None:
        text = line["text"]
        date_match = _DATE.search(text)
        if date_match is None and "phụ trách" not in text.lower():
            return None

        owner = ""
        if _OWNER.search(text):
            owner = line["speaker"]

        due_date = ""
        if date_match is not None:
            due_date = date_match.group(1) or date_match.group(2)

        return {"task": text, "owner": owner, "due_date": due_date, "evidence_segment_id": line["id"]}

    @staticmethod
    def _merge(partials_json: str) -> dict:
        parts = json.loads(partials_json)

        summaries = []
        topics = []
        decisions = []
        actions = []
        for part in parts:
            summaries.append(part.get("summary", ""))
            topics.extend(part.get("topics", []))
            decisions.extend(part.get("decisions", []))
            actions.extend(part.get("action_items", []))

        unique_topics = list(dict.fromkeys(topics))
        return {
            "summary": " ".join(summaries),
            "topics": unique_topics,
            "decisions": decisions,
            "action_items": actions,
        }


def _parse_transcript(transcript: str) -> list[dict]:
    lines = []
    for raw_line in transcript.splitlines():
        match = _LINE.match(raw_line)
        if match is not None:
            lines.append(match.groupdict())
    return lines


def _words(text: str) -> set[str]:
    return set(re.findall(r"\w+", text.lower()))
