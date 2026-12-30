from __future__ import annotations

import asyncio
import io
import shutil
import tempfile
from pathlib import Path, PurePath

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from meetmind.common.errors import Invalid
from meetmind.modules.document.models.document import ProcessedDocument


class LibreOfficeProcessor:
    def __init__(self, binary: str = "soffice", timeout_s: int = 120):
        self._binary = binary
        self._timeout = timeout_s

    async def process(self, filename: str, data: bytes) -> ProcessedDocument:
        if PurePath(filename).suffix.lower() == ".pdf":
            if not data.startswith(b"%PDF"):
                raise Invalid("Tệp PDF không hợp lệ")
            pdf = data
        else:
            pdf = await self._convert(filename, data)

        page_count = _count_pages(pdf)
        return ProcessedDocument(pdf=pdf, page_count=page_count)

    async def _convert(self, filename: str, data: bytes) -> bytes:
        if shutil.which(self._binary) is None:
            raise Invalid("Máy chủ chưa cài LibreOffice nên chưa chuyển được tệp Office sang PDF")

        with tempfile.TemporaryDirectory(prefix="meetmind-") as temporary_folder:
            folder = Path(temporary_folder)
            extension = PurePath(filename).suffix.lower()
            source_path = folder / ("source" + extension)
            source_path.write_bytes(data)

            await self._run_libreoffice(folder, source_path)

            pdf_path = folder / "source.pdf"
            if not pdf_path.exists():
                raise Invalid("Không chuyển được tài liệu sang PDF")
            return pdf_path.read_bytes()

    async def _run_libreoffice(self, folder: Path, source_path: Path) -> None:
        process = await asyncio.create_subprocess_exec(
            self._binary,
            f"-env:UserInstallation=file://{folder / 'profile'}",
            "--headless",
            "--convert-to",
            "pdf",
            "--outdir",
            str(folder),
            str(source_path),
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            await asyncio.wait_for(process.wait(), timeout=self._timeout)
        except asyncio.TimeoutError:
            process.kill()
            raise Invalid("Chuyển tài liệu sang PDF quá thời gian cho phép") from None


def _count_pages(pdf: bytes) -> int:
    try:
        reader = PdfReader(io.BytesIO(pdf))
        return len(reader.pages)
    except (PyPdfError, ValueError) as error:
        raise Invalid("Tệp PDF không hợp lệ hoặc bị hỏng") from error
