# Prompt 162 State Machine Verification

Observed state families include applications, interviews, offers, email messages, notification deliveries, tasks/runs, jobs, resumes, and agency moderation. Existing tests exercise key valid/invalid transitions, terminal-state guards, interview completion idempotency, email ambiguity, worker retry/dead states, and application evidence requirements.

Complete transition matrices, concurrent transitions, retention/deletion states, and MySQL-specific atomicity remain unverified. No undocumented states were introduced.
