# Administrative Privilege Boundary Report

Administrative agency moderation, marketplace moderation, user role changes, workflow administration, dashboards, and admin inspection use `super_admin_user` or `admin_user`. Candidate and agency direct API tests receive denial. User role changes validate the server-side target and protect admin accounts from modification through the ordinary role endpoint; actions are audited.

The model uses one `is_admin` flag, so a distinct Admin versus Super Admin policy is not implemented. This is a documented product/authorization gap, not silently changed in this sprint.
