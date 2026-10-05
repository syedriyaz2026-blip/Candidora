# Object-Level Authorization Report

The `owned()` helper constrains candidate-owned resources by both ID and authenticated user ID. Tested IDOR cases return 404 for foreign resumes, jobs, and applications, including download/update/delete attempts. Agency application, stage, interview, and job routes resolve the job/application relationship and verify membership against the actual agency ID.

No confirmed IDOR vulnerability was reproduced. Remaining tests should cover foreign interview/report IDs, notification IDs, exports, task/run IDs, membership removal, and nonexistent identifiers across all action routes.
