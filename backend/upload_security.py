"""Fast upload gate with an optional bounded external antivirus command."""

import shlex
import subprocess
import tempfile
from pathlib import Path

from backend.config import settings

EICAR = b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
EXECUTABLE_MAGICS = (b"MZ", b"\x7fELF", b"#!")


def scan_upload(content: bytes, filename: str) -> str | None:
    if EICAR in content:
        return "Known antivirus test signature detected"
    if content.startswith(EXECUTABLE_MAGICS):
        return "Executable content is not accepted as a resume"
    command = settings().antivirus_command.strip()
    if command:
        suffix = Path(filename).suffix[:12] or ".upload"
        temporary = tempfile.NamedTemporaryFile(prefix="candidora-scan-", suffix=suffix, delete=False)
        path = Path(temporary.name)
        try:
            temporary.write(content)
            temporary.close()
            args = shlex.split(command.replace("{path}", str(path)))
            if "{path}" not in command:
                args.append(str(path))
            try:
                result = subprocess.run(args, capture_output=True, timeout=10, check=False)
            except (OSError, subprocess.TimeoutExpired):
                return "Antivirus scanner unavailable or timed out"
            if result.returncode == 1:
                return "Antivirus scanner detected a threat"
            if result.returncode != 0:
                return "Antivirus scanner failed closed"
        finally:
            path.unlink(missing_ok=True)
    return None
