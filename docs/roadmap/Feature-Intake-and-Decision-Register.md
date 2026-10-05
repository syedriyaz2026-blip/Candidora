# Feature Intake and Decision Register

| Proposal | User problem / existing overlap | Security, cost, dependencies | Decision |
|---|---|---|---|
| Semantic/embedding matching | Better similarity; current deterministic matching and explanations already exist | Resume privacy, provider cost, consent, evaluation set | INVESTIGATE after core reliability |
| MFA/SSO/account recovery | Stronger account assurance; current sessions/passwords exist | Identity provider, recovery design, support process | REQUIREMENT DECISION |
| Malware/OCR resume processing | Safer/richer parsing; current bounded parser exists | Scanner service, sandbox, retention, cost | INVESTIGATE |
| Advanced analytics | Reporting value; dashboard already provides basic metrics | High-cardinality/privacy and data model scope | DEFER until demand evidence |
| More job integrations | Coverage; manual/public adapters exist | Terms, rate limits, credentials, legal review | INVESTIGATE per authorized source |
| Proctoring/recording | Not evidenced as required or implemented | Consent, privacy, security, major infrastructure | REJECT pending authoritative requirement |
| Payments/messaging | No confirmed requirement or supporting model | Financial/comms compliance and provider cost | DEFER |

No new feature should enter implementation without owner, acceptance criteria, privacy review, and dependency plan.
