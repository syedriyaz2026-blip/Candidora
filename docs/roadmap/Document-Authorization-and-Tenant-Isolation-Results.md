# Document Authorization and Tenant Isolation Results

Resume list, upload, update, reparse, download, and delete operations require the authenticated candidate role. Object access uses `owned(...)`, which scopes the requested row to the current user. Role links also validate resume ownership before use.

Regression coverage verifies that a second user cannot download or delete another user's resume and that foreign resume identifiers are rejected. No recruiter/agency document-sharing workflow is implemented in this scope; access should not be inferred from agency membership alone.
