"""Publish validated staged audio without overwriting existing files."""
from pathlib import Path
import os
from typing import Callable

def publish_audio(staged: Path, destination: Path,
                  validate: Callable[[Path], bool]) -> Path:
    staged = Path(staged)
    destination = Path(destination)
    if not staged.is_file() or staged.is_symlink() or staged.stat().st_size == 0:
        raise ValueError("Invalid staged file")
    if not validate(staged):
        raise ValueError("Audio validation failed")
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Hard-link publication is atomic and refuses an existing destination.
    # Staging must reside on the same filesystem; fail closed otherwise.
    os.link(staged, destination)
    staged.unlink()
    return destination
