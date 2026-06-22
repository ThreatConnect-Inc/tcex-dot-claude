## Upload Group Attachment

This snippet will upload a file attachment to a group in ThreatConnect.

```python
group = self.tcex.api.tc.v3.group(id=group_id)

# Only ["Document", "Report"] group types support attachments.
response = group.upload(file_content)
if not response.ok:
    print(f'The upload failed: {response.reason}')
```
## Upload Group Attachment (Update If Exists)

This snippet will upload a file attachment to a group in ThreatConnect. If the attachment already exists, it will be updated.

```python
group = self.tcex.api.tc.v3.group(id=group_id)

# Only ["Document", "Report"] group types support attachments.
response = group.upload(file_content, params={'updateIfExists': True})
if not response.ok:
    print(f'The upload failed: {response.reason}')
```
