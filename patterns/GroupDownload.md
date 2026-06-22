## Download Group Attachment

This snippet will download the content of a group attachment from ThreatConnect.

```python
group = self.tcex.api.tc.v3.group(id=group_id)
content = group.download()  # file pdf is returned as bytes
if not group.request.ok:
    print(f'The download failed: {group.request.reason}')
```
## Download Group PDF

This snippet will download the Group PDF from ThreatConnect.

```python
group = self.tcex.api.tc.v3.group(id=group_id)
pdf = group.pdf()  # file content is returned as bytes
if not group.request.ok:
    print(f'The download failed: {group.request.reason}')
```
