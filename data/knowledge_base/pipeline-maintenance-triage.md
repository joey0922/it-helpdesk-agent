# Cross-System Pipeline Failure After Maintenance

If Jenkins jobs start timing out and Tableau data stops updating after a maintenance window, avoid treating it as a single-application issue.

## Diagnostic Pattern

1. Confirm which systems are failing: Jenkins, Snowflake, Tableau, Airflow, or internal APIs.
2. Identify the first failing job and the last successful run time.
3. Compare the incident start with the latest maintenance window or credential rotation.
4. Check whether downstream failures are caused by upstream timeout, authentication, or schema drift.

## Escalate Criteria

- The issue spans build, data, and reporting systems.
- Root cause is not attributable with high confidence from read-only evidence.
- A production fix, rollback, or secret rotation may be required.
