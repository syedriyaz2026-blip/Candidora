# Prompt 167 Security Incident Scenario Register

| Scenario | Preventive control | Detection/containment | Recovery evidence |
|---|---|---|---|
| Stolen session | Server-side session revocation/expiry/active check | Local auth/session state; no centralized alert | Synthetic logout/deactivation tests |
| Failed-login abuse | DB attempt throttle and dummy hash | AuthAttempt rows; no alert route | Threshold test passed |
| Revoked agency member | Per-request active membership check | Authorization denial | Representative API tests; full in-flight race open |
| Admin misuse | Admin dependency and audit helper | Audit row/admin view | Marketplace/workflow tests |
| Unauthorized resume access | Ownership and generated storage keys | 404/denial | Cross-user download tests |
| Secret exposure | Filtered public output, sanitized logs/errors | Local source review | No live secret rotation |
| Provider compromise | Encrypted credentials/explicit provider config | Error/task state | Live provider recovery unverified |
