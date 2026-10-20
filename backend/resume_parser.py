import io
import re
import zipfile

from docx import Document
from pypdf import PdfReader

PARSER_VERSION = "structured-v2"

SKILLS = [
    "Python",
    "FastAPI",
    "Django",
    "Flask",
    "SQL",
    "MySQL",
    "PostgreSQL",
    "AWS",
    "Azure",
    "GCP",
    "Docker",
    "Kubernetes",
    "Kafka",
    "Redis",
    "React",
    "TypeScript",
    "JavaScript",
    "Node.js",
    "Java",
    "Go",
    "C++",
    "C#",
    "Git",
    "Linux",
    "Terraform",
    "REST",
    "GraphQL",
    "TensorFlow",
    "PyTorch",
    "Pandas",
    "Spark",
    "Airflow",
    "MongoDB",
    "HTML",
    "CSS",
    "CI/CD",
    "LLM",
    "NLP",
    "Machine Learning",
]


def contains(text, term):
    return bool(re.search(r"(?<!\w)" + re.escape(term.casefold()) + r"(?!\w)", text.casefold()))


def extract_skills(text, vocabulary=None):
    return sorted({skill for skill in (vocabulary or SKILLS) if contains(text, skill)}, key=str.casefold)


def parse_resume(content: bytes, suffix: str):
    if suffix == ".txt":
        text = content.decode("utf-8-sig")
    elif suffix == ".pdf":
        if not content.startswith(b"%PDF"):
            raise ValueError("This is not a valid PDF")
        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted or len(reader.pages) > 30:
            raise ValueError("Use an unencrypted resume with at most 30 pages")
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
    elif suffix == ".docx":
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            if sum(i.file_size for i in archive.infolist()) > 25_000_000:
                raise ValueError("DOCX expands beyond the permitted size")
        document = Document(io.BytesIO(content))
        text = "\n".join(
            [p.text for p in document.paragraphs]
            + [cell.text for table in document.tables for row in table.rows for cell in row.cells]
        )
    else:
        raise ValueError("Supported resume formats: PDF, DOCX, TXT")
    text = text.strip()[:100000]
    if len(text) < 30:
        raise ValueError("No readable resume text found. Export scanned files as searchable PDF or TXT.")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    emails = re.findall(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}", text)
    phones = re.findall(r"(?<!\d)\+?\d[\d ()-]{8,}\d", text)
    experience = re.findall(r"(\d+(?:\.\d+)?)\+?\s*years?\s*(?:of\s*)?(?:experience|in|of)", text, re.I)
    sections, active = {}, "summary"
    headings = {
        "experience",
        "work experience",
        "employment history",
        "education",
        "certifications",
        "projects",
        "achievements",
        "skills",
        "technical skills",
        "tools",
        "summary",
    }
    for line in lines[1:]:
        key = line.lower().strip(":")
        if key in headings:
            active = "experience" if key == "work experience" else key
        else:
            sections.setdefault(active, []).append(line)
    return {
        "name": lines[0][:120],
        "email": emails[0] if emails else "",
        "phone": phones[0] if phones else "",
        "summary": "\n".join(sections.get("summary", []))[:2000],
        "skills": extract_skills(text),
        "years_experience": max(map(float, experience), default=None),
        "experience": sections.get("experience", sections.get("employment history", [])),
        "employment_history": sections.get("experience", sections.get("employment history", [])),
        "education": sections.get("education", []),
        "certifications": sections.get("certifications", []),
        "projects": sections.get("projects", []),
        "achievements": sections.get("achievements", []),
        "tools": extract_skills(text),
        "text": text,
        "parser": PARSER_VERSION,
        "ocr": "not-configured" if not text else "not-needed",
        "review_required": True,
        "notice": "Extracted fields are estimates. Review skills, experience, and qualifications before matching. Missing facts are left blank.",
    }
