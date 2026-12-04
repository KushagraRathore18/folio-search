"""Read text and PDF notes from one directory and report every skipped entry."""

import os
import stat
from pathlib import Path

from pypdf import PdfReader, apply_configuration


MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_PDF_PAGES = 200
MAX_PDF_CHARS = 1_000_000


def extract_pdf(stream):
    """Read text in page order. Blank pages contribute no search terms."""
    if stream.read(5) != b"%PDF-":
        raise ValueError("Invalid PDF header.")
    stream.seek(0)
    pages = []
    length = 0
    try:
        # Limit large compressed streams and deep page trees during parsing as well.
        with apply_configuration(page_tree_maximum_page_entries=4096,
                                 zlib_maximum_output_length=16_000_000,
                                 stream_decoding_work_maximum_length=32_000_000):
            reader = PdfReader(stream, strict=True)
            if reader.is_encrypted:
                raise ValueError("Encrypted PDFs are not supported.")
            if len(reader.pages) > MAX_PDF_PAGES:
                raise ValueError(f"PDF exceeds the {MAX_PDF_PAGES}-page limit.")
            for page in reader.pages:
                text = (page.extract_text() or "").strip()
                if text:
                    length += len(text) + (2 if pages else 0)
                    if length > MAX_PDF_CHARS:
                        raise ValueError("PDF exceeds the extracted-text limit.")
                    pages.append(text)
    except ValueError:
        raise
    except Exception as exc:
        # The PDF parser can raise different exceptions for malformed objects.
        raise ValueError("Could not read PDF. It may be damaged or exceed parser limits.") from exc
    if not pages:
        raise ValueError("This PDF contains no searchable text. Scanned PDFs are not supported.")
    return "\n\n".join(pages)


def read_document(stream, filename):
    if Path(filename).suffix.lower() == ".pdf":
        stream.seek(0, 2)
        if stream.tell() > MAX_FILE_BYTES:
            raise ValueError("PDF exceeds 10 MiB.")
        stream.seek(0)
        return extract_pdf(stream)
    try:
        text = stream.read().decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("Unreadable encoding (binary or non-UTF8)") from exc
    if not text:
        raise ValueError("Empty file")
    if not text.strip():
        raise ValueError("Whitespace-only file")
    return text


def load_directory(folder_path: str, *, allowed_names=None) -> dict:
    """Return valid documents and skipped entries from *folder_path*.

    Only immediate children are indexed. A failed folder validation raises
    ValueError so callers can keep their previous index active.
    """
    if not folder_path.strip() or "\x00" in folder_path:
        raise ValueError("Provide a valid, non-empty folder path.")
    try:
        folder = Path(folder_path).expanduser().resolve(strict=True)
        entries = sorted(folder.iterdir(), key=lambda path: (path.name.casefold(), path.name))
    except FileNotFoundError as exc:
        raise ValueError(f"Folder does not exist: {folder_path}") from exc
    except NotADirectoryError as exc:
        raise ValueError(f"Path is not a directory: {folder_path}") from exc
    except (OSError, RuntimeError) as exc:
        raise ValueError(f"Cannot read directory {folder_path}: {exc}") from exc

    documents = []
    skipped = []
    for entry in entries:
        if allowed_names is not None and (entry.name not in allowed_names or entry.is_symlink()):
            continue
        try:
            target = entry.resolve(strict=True)
            if not target.is_relative_to(folder):
                skipped.append({"filename": entry.name, "reason": "Symlink points outside the selected folder"})
                continue

            file_stat = target.stat()
            if stat.S_ISDIR(file_stat.st_mode):
                skipped.append({"filename": entry.name, "reason": "Subdirectory (not indexed)"})
                continue
            if not stat.S_ISREG(file_stat.st_mode):
                skipped.append({"filename": entry.name, "reason": "Not a regular file"})
                continue

            # Explicitly check mode bits because privileged test runners can
            # read a 000 file despite it being unreadable to a normal user.
            if os.name == "posix" and not file_stat.st_mode & (
                stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH
            ):
                raise PermissionError("File has no read permission")

            with target.open("rb") as note:
                content = read_document(note, entry.name)
            documents.append({"filename": entry.name, "content": content})
        except PermissionError:
            skipped.append({"filename": entry.name, "reason": "Permission denied"})
        except ValueError as exc:
            skipped.append({"filename": entry.name, "reason": str(exc)})
        except IsADirectoryError:
            skipped.append({"filename": entry.name, "reason": "Subdirectory (not indexed)"})
        except OSError as exc:
            skipped.append({"filename": entry.name, "reason": f"I/O error: {exc.strerror or exc}"})
        except RuntimeError:
            skipped.append({"filename": entry.name, "reason": "Could not resolve symlink"})

    return {"documents": documents, "skipped": skipped}
