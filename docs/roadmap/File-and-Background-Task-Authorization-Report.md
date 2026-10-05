# File and Background Task Authorization Report

Resume listing, update, reparse, download, and deletion use candidate ownership checks and generated storage keys. Account export is authenticated and filters sensitive fields. Direct tests cover cross-user resume access and export filtering.

Scheduler/run endpoints use authenticated ownership for schedules, runs, retries, and cancellation. Worker execution is database/task controlled and not a public arbitrary task endpoint. Redis/Celery and post-permission-change task policy remain unverified. Full foreign task, notification, interview report, attachment, and export identifier matrix remains open.
