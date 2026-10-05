# Account Deletion and Deactivation Assessment

The implemented account deletion endpoint requires the authenticated session, current password, and exact `DELETE MY ACCOUNT` confirmation. It deletes the user transactionally with database cascades, commits, then unlinks owned resume files and clears the session cookie. Disabled accounts cannot authenticate because `current_user` checks `active`.

Deletion is not anonymization or deactivation. There is no separate user-facing deactivation workflow, pending-deletion state, cleanup queue, retry record, or approved retention exception. A filesystem unlink failure after the database commit can leave an orphan file and return an error after the account is already removed. No destructive production test was run.
