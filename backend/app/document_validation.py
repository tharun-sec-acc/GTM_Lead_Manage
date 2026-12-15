"""Bounded signature and Office archive checks before storage or extraction."""
from io import BytesIO
from zipfile import BadZipFile, ZipFile

from fastapi import HTTPException

_SIGNATURES = {
    ".pdf": (b"%PDF-",),
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".jpg": (b"\xff\xd8\xff",),
    ".gif": (b"GIF87a", b"GIF89a"),
    ".webp": (b"RIFF",),
    ".doc": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",),
    ".xls": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",),
}
_OFFICE = {".docx": "word/document.xml", ".xlsx": "xl/workbook.xml"}


def validate_document(ext: str, data: bytes):
    if ext in _SIGNATURES:
        if data.startswith(_SIGNATURES[ext]) and (ext != ".webp" or data[8:12] == b"WEBP"):
            return
    elif ext in _OFFICE:
        try:
            with ZipFile(BytesIO(data)) as archive:
                entries = archive.infolist()
                if (len(entries) <= 2000 and _OFFICE[ext] in archive.namelist()
                        and sum(entry.file_size for entry in entries) <= 50 * 1024 * 1024
                        and not any(entry.flag_bits & 1 for entry in entries)):
                    return
        except (BadZipFile, UnicodeError):
            pass
    elif ext in {".txt", ".csv", ".md", ".markdown"} and data and b"\x00" not in data:
        return
    raise HTTPException(422, "The file content does not match a supported document format.")
