from __future__ import annotations

import io

from docx import Document
from docx.document import Document as DocxDocument
from docx.shared import Pt

from meetmind.modules.meeting.models.meeting import Meeting, Participant
from meetmind.modules.minutes.models.minutes import Minutes


class DocxExporter:
    content_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    extension = "docx"

    def export(self, meeting: Meeting, minutes: Minutes, participants: list[Participant]) -> bytes:
        document = Document()
        normal_font = document.styles["Normal"].font
        normal_font.name = "Calibri"
        normal_font.size = Pt(11)

        self._add_header(document, meeting, participants)
        self._add_summary(document, minutes)
        self._add_decisions(document, minutes)
        self._add_action_items(document, minutes)

        buffer = io.BytesIO()
        document.save(buffer)
        return buffer.getvalue()

    def _add_header(self, document: DocxDocument, meeting: Meeting, participants: list[Participant]) -> None:
        document.add_heading("BIÊN BẢN CUỘC HỌP", level=0)
        title = document.add_paragraph(meeting.title)
        title.runs[0].bold = True

        when = meeting.started_at or meeting.scheduled_at or meeting.created_at
        if when:
            document.add_paragraph(f"Thời gian: {when:%d/%m/%Y %H:%M}")

        names = ", ".join(participant.name for participant in participants)
        document.add_paragraph("Thành phần tham dự: " + names)

    def _add_summary(self, document: DocxDocument, minutes: Minutes) -> None:
        document.add_heading("1. Tóm tắt", level=1)
        document.add_paragraph(minutes.summary or "—")

        if minutes.topics:
            document.add_heading("2. Nội dung thảo luận", level=1)
            for topic in minutes.topics:
                document.add_paragraph(topic, style="List Bullet")

    def _add_decisions(self, document: DocxDocument, minutes: Minutes) -> None:
        document.add_heading("3. Kết luận và quyết định", level=1)
        if not minutes.decisions:
            document.add_paragraph("Không có quyết định được ghi nhận.")
            return
        for decision in minutes.decisions:
            document.add_paragraph(decision.text, style="List Number")

    def _add_action_items(self, document: DocxDocument, minutes: Minutes) -> None:
        document.add_heading("4. Công việc được giao", level=1)
        if not minutes.action_items:
            document.add_paragraph("Không có công việc nào được giao.")
            return

        table = document.add_table(rows=1, cols=3)
        table.style = "Table Grid"
        headings = ("Người phụ trách", "Công việc", "Thời hạn")
        for cell, heading in zip(table.rows[0].cells, headings):
            cell.text = heading
            cell.paragraphs[0].runs[0].bold = True

        for action_item in minutes.action_items:
            cells = table.add_row().cells
            cells[0].text = action_item.owner or "—"
            cells[1].text = action_item.task
            cells[2].text = action_item.due_date or "—"
