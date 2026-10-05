# Prompt 170 Organization Concurrency and Data Integrity

Database constraints protect unique agency owners and agency/user membership pairs. Current agency selection uses deterministic ordering. Application-level duplicate checks provide clear conflicts for member creation.

True concurrent membership creation, role changes, owner removal/transfer, revocation during tasks, and MySQL locking were not run. No migration or schema change was justified.
