## Add a Artifact to Group Association

This snippet will add a artifact to group association.

```python
artifact = self.tcex.api.tc.v3.artifact(id=artifact_id)
associated_group = self.tcex.api.tc.v3.group(id=associated_group_id)

# Stage the association to be added upon group update
artifact.stage_associated_group(associated_group)
artifact.update()
```
## Add a Artifact to Indicator Association

This snippet will add a artifact to indicator association.

```python
artifact = self.tcex.api.tc.v3.artifact(id=artifact_id)
associated_indicator = self.tcex.api.tc.v3.indicator(id=associated_indicator_id)

# Stage the association to be added upon artifact update
artifact.stage_associated_indicator(associated_indicator)
artifact.update()
```
