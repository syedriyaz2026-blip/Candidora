# Prompt 167 Credential and Session Revocation Verification

Sessions are centrally stored and checked on every protected request. Logout revokes the server-side session and clears the cookie. Expired, malformed, revoked, inactive-account, and CSRF-invalid access is rejected in local tests. Agency membership is checked from current database state rather than trusted client fields.

No refresh-token flow or password-change/session-rotation endpoint was found in the inspected implementation. Immediate revocation of already-issued signed cookies is supported through the session row; key rotation and multi-session administrative revocation are not implemented/verified.
