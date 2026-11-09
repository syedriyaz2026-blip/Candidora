"""Read-only public job board adapters. Unsupported operations are explicit."""

import html
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx

from backend.resume_parser import extract_skills


class NotSupported(Exception):
    pass


class SourceUnavailable(Exception):
    pass


def plain_text(value):
    return re.sub(r"<[^>]+>", " ", html.unescape(html.unescape(value or ""))).strip()


@dataclass
class JobSourceAdapter:
    config: dict
    supports_search: bool = False
    supports_submit: bool = False
    allowed_fetch_hosts = frozenset()

    def search_jobs(self):
        raise NotSupported("NOT_SUPPORTED: import a job or open this platform manually")

    def get_job_details(self, job_id):
        raise NotSupported("NOT_SUPPORTED: open the original job link")

    def get_application_form(self, job_id):
        raise NotSupported("NOT_SUPPORTED: complete the form on the employer's website")

    def prepare_application(self, profile, resume, answers):
        return {"profile": profile, "resume": resume, "answers": answers, "submission": "MANUAL"}

    def submit_application(self, *args, **kwargs):
        raise NotSupported("NOT_SUPPORTED: manual submission required; no application has been submitted")

    def get_contacts(self, job_id):
        raise NotSupported("NOT_SUPPORTED: add a legitimately obtained business contact")

    def health_check(self):
        return {"status": "MANUAL", "search": False, "application": False}

    def fetch(self, url, params=None):
        # Destinations are constructed from fixed provider origins and a validated board slug.
        parsed = urlsplit(url)
        hostname = (parsed.hostname or "").lower()
        if (
            parsed.scheme != "https"
            or parsed.username
            or parsed.password
            or hostname not in self.allowed_fetch_hosts
        ):
            raise SourceUnavailable("Source URL is not an approved HTTPS provider")
        try:
            with httpx.Client(timeout=20, follow_redirects=False, trust_env=False) as client:
                with client.stream("GET", url, params=params) as response:
                    response.raise_for_status()
                    data = bytearray()
                    for chunk in response.iter_bytes():
                        data.extend(chunk)
                        if len(data) > 10_000_000:
                            raise SourceUnavailable("Source response exceeds the 10 MB limit")
                    import json

                    return json.loads(data)
        except httpx.HTTPStatusError as exc:
            raise SourceUnavailable(
                f"Source returned HTTP {exc.response.status_code}; respect the provider limit"
            ) from None
        except (httpx.HTTPError, ValueError):
            raise SourceUnavailable("Source could not be reached or returned invalid data") from None

    def board(self):
        board = self.config.get("board", "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", board):
            raise SourceUnavailable("Configure a valid public board identifier")
        return board


class GreenhouseAdapter(JobSourceAdapter):
    allowed_fetch_hosts = frozenset({"boards-api.greenhouse.io"})

    def search_jobs(self):
        board = self.board()
        payload = self.fetch(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs", {"content": "true"})
        results = []
        for job in payload.get("jobs", [])[:5000]:
            description = plain_text(job.get("content"))
            results.append(
                {
                    "external_id": str(job["id"]),
                    "title": job["title"],
                    "company": self.config.get("company") or board,
                    "location": job.get("location", {}).get("name", ""),
                    "description": description or "See the employer's original job description.",
                    "url": job["absolute_url"],
                    "skills": extract_skills(description),
                }
            )
        return results

    def health_check(self):
        self.search_jobs()
        return {"status": "CONNECTED", "search": True, "application": False}


class LeverAdapter(JobSourceAdapter):
    allowed_fetch_hosts = frozenset({"api.lever.co"})

    def search_jobs(self):
        board = self.board()
        jobs = self.fetch(f"https://api.lever.co/v0/postings/{board}", {"mode": "json"})
        results = []
        for job in jobs[:5000]:
            description = plain_text(job.get("descriptionPlain") or job.get("description"))
            description += "\n" + "\n".join(plain_text(item.get("content")) for item in job.get("lists", []))
            category = job.get("categories") or {}
            results.append(
                {
                    "external_id": job["id"],
                    "title": job["text"],
                    "company": self.config.get("company") or board,
                    "location": category.get("location", ""),
                    "description": description or "See the employer's original job description.",
                    "url": job["applyUrl"],
                    "skills": extract_skills(description),
                    "employment_type": category.get("commitment", "Unknown"),
                    "work_mode": "Remote" if job.get("workplaceType") == "remote" else "Unknown",
                }
            )
        return results

    def health_check(self):
        self.search_jobs()
        return {"status": "CONNECTED", "search": True, "application": False}


class LinkedInAdapter(JobSourceAdapter):
    pass


class NaukriAdapter(JobSourceAdapter):
    pass


class IndeedAdapter(JobSourceAdapter):
    pass


def adapter_for(source):
    cls = {
        "greenhouse": GreenhouseAdapter,
        "lever": LeverAdapter,
        "linkedin": LinkedInAdapter,
        "naukri": NaukriAdapter,
        "indeed": IndeedAdapter,
    }.get(source.adapter, JobSourceAdapter)
    return cls(source.config)
