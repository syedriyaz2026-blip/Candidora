# Source adapters

`JobSourceAdapter` defines search, detail, form, preparation, submission, contacts and health operations. Unsupported operations raise NOT_SUPPORTED. Supported adapters are selected by validated configuration, not embedded in the workflow engine.

| Source | Search | Submission | Authentication |
| --- | --- | --- | --- |
| Greenhouse public board | Public list API with descriptions | Manual | None for public GET |
| Lever public board | Public postings API | Manual | None for public GET |
| Manual import | User-provided job data | Manual | Workspace session |
| LinkedIn, Naukri, Indeed, Foundit, Wellfound, Glassdoor, Shine, Internshala, Cutshort, Hirist, Instahyre, Workday, other company pages | Manual import | Manual | No portal credentials collected |

Official references: [Greenhouse Job Board API](https://docs.greenhouse.io/job-board.html) and [Lever Postings API](https://github.com/lever/postings-api). Greenhouse application POST requires an employer Job Board API key; public discovery access is not authorization to submit. This version deliberately leaves submission unsupported until a verified, authorized adapter is implemented.

Configure a board slug (letters, digits, hyphens, underscores) and company display name. Requests are constructed against fixed public provider origins. Redirects are disabled; responses are size-bounded; timeouts are finite. Arbitrary user-supplied URLs are stored as outbound links, not fetched by the server. No CAPTCHA, MFA, robots or platform-security evasion exists.

To extend: implement the adapter interface, validate its configuration schema, document legal/technical capabilities, add recorded fixture tests, define rate limits and safe retry behavior, and require receipt evidence before implementing submission state changes. Collect only public/authorized business contacts. Never infer or scrape private contact information.

Contact suggestions operate only on the imported job description. They accept conservative role-mailbox patterns such as `careers@company.example`, preserve the job URL as provenance, exclude known personal-mail domains, and always default outreach consent to false. They neither crawl external pages nor infer personal email addresses.
