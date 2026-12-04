"""Read UTF-8 notes from one directory and report every skipped entry."""

import os
import stat
from pathlib import Path


def load_directory(folder_path: str) -> dict:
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

            with target.open(encoding="utf-8", newline="") as note:
                content = note.read()
            if not content:
                skipped.append({"filename": entry.name, "reason": "Empty file"})
                continue
            if not content.strip():
                skipped.append({"filename": entry.name, "reason": "Whitespace-only file"})
                continue
            documents.append({"filename": entry.name, "content": content})
        except PermissionError:
            skipped.append({"filename": entry.name, "reason": "Permission denied"})
        except UnicodeDecodeError:
            skipped.append(
                {"filename": entry.name, "reason": "Unreadable encoding (binary or non-UTF8)"}
            )
        except IsADirectoryError:
            skipped.append({"filename": entry.name, "reason": "Subdirectory (not indexed)"})
        except OSError as exc:
            skipped.append({"filename": entry.name, "reason": f"I/O error: {exc.strerror or exc}"})
        except RuntimeError:
            skipped.append({"filename": entry.name, "reason": "Could not resolve symlink"})

    return {"documents": documents, "skipped": skipped}
