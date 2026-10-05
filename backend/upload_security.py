"""Fast, deterministic upload gate used before parsing or persistence."""

EICAR = b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
EXECUTABLE_MAGICS = (b"MZ", b"\x7fELF", b"#!")


def scan_upload(content: bytes, filename: str) -> str | None:
    if EICAR in content:
        return "Known antivirus test signature detected"
    if content.startswith(EXECUTABLE_MAGICS):
        return "Executable content is not accepted as a resume"
    return None
