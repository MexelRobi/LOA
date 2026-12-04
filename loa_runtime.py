"""Runtime helpers shared by LOA's executable and development modes."""

import shutil
import sys
from pathlib import Path


def resolve_executable_path(*, compiled: bool) -> Path:
    """Resolve LOA's executable, avoiding Nuitka's temporary onefile path."""
    if compiled:
        return Path(shutil.which(sys.argv[0]) or sys.argv[0]).resolve()
    return Path(sys.executable).resolve()
