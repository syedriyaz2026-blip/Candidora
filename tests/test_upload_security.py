from backend.config import settings
from backend.upload_security import scan_upload


def test_optional_antivirus_scanner_fails_closed(monkeypatch):
    monkeypatch.setattr(settings(), "antivirus_command", 'python -c "import sys; sys.exit(1)"')
    assert "threat" in (scan_upload(b"safe resume text", "resume.txt") or "").lower()


def test_optional_antivirus_scanner_allows_clean_result(monkeypatch):
    monkeypatch.setattr(settings(), "antivirus_command", 'python -c "import sys; sys.exit(0)"')
    assert scan_upload(b"safe resume text", "resume.txt") is None
