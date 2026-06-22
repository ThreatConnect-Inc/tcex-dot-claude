## Update Artifact File Data

This snippet will update a artifacts "File Data" in ThreatConnect.

```python
artifact = self.tcex.api.tc.v3.artifact(id=artifact_id)

# File Data is just one of the many properties that can be updated.
artifact.model.file_data = file_data

artifact.update()
```
