# VPN Disconnect Troubleshooting

Employees working remotely may see the VPN disconnect every 10 to 15 minutes after network roaming, stale tunnel state, or Wi-Fi power saving changes.

## Guided Checks

1. Change gateway selection from Auto to us-east-2.
2. Disable wireless adapter power saving.
3. Flush DNS and clear stale tunnel routes on managed Windows devices.
4. Retest for at least 20 minutes.

## Escalate When

- Multiple internal tools fail and status data shows a shared gateway incident.
- The device is unmanaged or there are endpoint certificate errors.
- The issue persists after the guided checks.
