"""Create a new single-file artifact without replacing a previous result."""

import os
import tempfile
from pathlib import Path


def require_new(path):
    path = Path(path)
    if path.exists() or path.is_symlink():
        raise ValueError(
            f"Output already exists: {path}. It was not changed; choose a new output filename, compare results, then update the reference to the accepted version."
        )
    return path


def write_new(path, content):
    path = require_new(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = content.encode("utf-8") if isinstance(content, str) else content
    staged = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
            staged = Path(file.name)
            file.write(raw)
        try:
            os.link(staged, path)
        except FileExistsError as error:
            raise ValueError(
                f"Output appeared during processing: {path}. It was not replaced; choose a new filename and retry."
            ) from error
    finally:
        if staged is not None:
            staged.unlink(missing_ok=True)
