"""Conservative contact suggestions from already imported public job descriptions."""

import re

PERSONAL_DOMAINS = {
    "gmail.com",
    "outlook.com",
    "hotmail.com",
    "yahoo.com",
    "icloud.com",
    "proton.me",
    "protonmail.com",
    "live.com",
}


def business_contacts(job):
    results = []
    for email in sorted(set(re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", job.description))):
        local, domain = email.lower().split("@", 1)
        if domain in PERSONAL_DOMAINS or not re.fullmatch(
            r"(?:careers?|jobs?|hiring|recruit(?:ing|ment|er)?|talent|hr)"
            r"(?:[._+-](?:team|contact|global|[a-z]{2,3}))?",
            local,
        ):
            continue
        results.append(
            {
                "name": "Hiring team",
                "company": job.company,
                "email": email,
                "designation": "Public hiring contact",
                "source": job.url,
                "consent": False,
                "confidence": "Role mailbox found verbatim in this job description; verify before outreach.",
            }
        )
    return results
