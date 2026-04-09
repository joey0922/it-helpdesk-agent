# Jenkins Timeout And Tableau Staleness After Maintenance

Following a Friday maintenance window, a data pipeline began timing out in Jenkins and downstream Tableau extracts stopped refreshing.

Resolution: incident was escalated with exact job name, last successful run timestamp, and maintenance change record. Root cause was a rotated warehouse credential not updated on one Jenkins worker.
