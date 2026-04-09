# Salesforce Performance Triage

When Salesforce becomes slow, first determine whether the issue is isolated to one user or shared by a location, team, or browser cohort.

## Guided Checks

1. Ask whether coworkers in the same office also see slow page loads.
2. Confirm whether the issue started after a browser update, office network change, or Salesforce release window.
3. Retry the same flow in an incognito window with browser extensions disabled.
4. Capture the slowest page type: dashboard, opportunity, report, or search.

## Safe Self-Service Path

- If the issue is isolated to one device, clear cached site data, retest in incognito, and compare a second browser.
- If multiple users in the same office are affected, treat it as a shared incident and avoid repeated local resets.

## Escalate When

- Multiple employees in one office are affected for more than 30 minutes.
- Status data or CRM monitoring indicates a regional degradation.
- Slow performance blocks customer-facing workflows and a workaround is not sufficient.
