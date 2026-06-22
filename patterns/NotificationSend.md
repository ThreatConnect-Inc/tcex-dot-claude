## Send Notification to Organization

This snippet will send a notification to an Org in ThreatConnect.

```python
notification = self.tcex.api.tc.v2.notification
notification.org(
    notification_type=notification_type,  # e.g., "System Alert"
    priority=priority,  # e.g., High,
)
status = notification.send(message=message)
```
## Send Notification to Recipient

This snippet will send a notification to a recipient in ThreatConnect.

```python

notification = self.tcex.api.tc.v2.notification
notification.recipients(
    notification_type=notification_type,  # e.g., "System Alert"
    recipients=recipients,  # e.g., "myuser@example.com"
    priority=priority,  # e.g., High,
)
status = notification.send(message=message)
```
