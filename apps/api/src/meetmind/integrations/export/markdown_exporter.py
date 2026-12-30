from __future__ import annotations

from meetmind.modules.meeting.models.meeting import Meeting, Participant
from meetmind.modules.minutes.models.minutes import Minutes


class MarkdownExporter:
    content_type = "text/markdown; charset=utf-8"
    extension = "md"

    def export(self, meeting: Meeting, minutes: Minutes, participants: list[Participant]) -> bytes:
        lines = self._header_lines(meeting, participants)
        lines += ["## Tóm tắt", "", minutes.summary or "—", ""]
        lines += self._topic_lines(minutes)
        lines += self._decision_lines(minutes)
        lines += self._action_item_lines(minutes)

        text = "\n".join(lines) + "\n"
        return text.encode("utf-8")

    def _header_lines(self, meeting: Meeting, participants: list[Participant]) -> list[str]:
        lines = [f"# Biên bản cuộc họp: {meeting.title}", ""]
        when = meeting.started_at or meeting.scheduled_at or meeting.created_at
        if when:
            lines.append(f"**Thời gian:** {when:%d/%m/%Y %H:%M}  ")

        names = ", ".join(participant.name for participant in participants)
        lines += ["**Tham dự:** " + names, ""]
        return lines

    def _topic_lines(self, minutes: Minutes) -> list[str]:
        if not minutes.topics:
            return []
        lines = ["## Nội dung thảo luận", ""]
        for topic in minutes.topics:
            lines.append(f"- {topic}")
        lines.append("")
        return lines

    def _decision_lines(self, minutes: Minutes) -> list[str]:
        lines = ["## Kết luận và quyết định", ""]
        if not minutes.decisions:
            lines.append("Không có quyết định được ghi nhận.")
        for number, decision in enumerate(minutes.decisions, 1):
            lines.append(f"{number}. {decision.text}")
        return lines

    def _action_item_lines(self, minutes: Minutes) -> list[str]:
        lines = ["", "## Công việc được giao", ""]
        if not minutes.action_items:
            lines.append("Không có công việc nào được giao.")
            return lines

        lines += ["| Người phụ trách | Công việc | Thời hạn |", "|---|---|---|"]
        for action_item in minutes.action_items:
            owner = action_item.owner or "—"
            due_date = action_item.due_date or "—"
            lines.append(f"| {owner} | {action_item.task} | {due_date} |")
        return lines
