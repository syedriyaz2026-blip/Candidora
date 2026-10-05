# Notification Authorization and Tenant Isolation Results

Notification list, read, and read-all endpoints filter by the authenticated user's `user_id`. Business notification recipients are selected from server-side application, job, interview, and agency records; clients do not provide an arbitrary recipient for privileged events. Notification links do not bypass endpoint authorization.

Synthetic API and marketplace tests cover own-user notification access and cross-user boundaries. Cross-agency membership revocation under concurrent delivery remains unverified. No private recruiter note was added to notification content in the inspected flows.
