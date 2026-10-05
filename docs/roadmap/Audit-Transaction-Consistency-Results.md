# Audit Transaction Consistency Results

For inspected successful workflows, the audit row is added to the same SQLAlchemy transaction as the business mutation and committed by the endpoint. A rollback removes both pending business and audit changes. The account export records its audit event before its final commit.

The helper itself does not independently commit or guarantee persistence. There is no audit reconciliation process for a business change that commits without an audit row, and no durable event pipeline for worker actions. External logs are separate from database transactions. These limitations prevent a claim of complete audit coverage.
