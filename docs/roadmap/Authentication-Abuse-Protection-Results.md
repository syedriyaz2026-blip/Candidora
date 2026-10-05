# Authentication Abuse Protection Results

Registration and login call `check_auth_rate()` before password/account work. The check commits the attempt record, uses a dummy password hash for unknown users, and returns a generic invalid-credentials response. The local regression suite verifies the 429 threshold and authentication behavior.

The current key uses the direct socket peer and does not trust `X-Forwarded-For` or `Forwarded` headers. This prevents simple header spoofing but requires an explicitly configured trusted proxy to preserve useful client attribution in deployment. Password recovery and verification throttling are not implemented as separate flows in the inspected product.
