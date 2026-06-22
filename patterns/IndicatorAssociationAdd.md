## Add an Indicator to Group Association

This snippet will add an indicator to group association.

```python
indicator = self.tcex.api.tc.v3.indicator(id=indicator_id)
associated_group = self.tcex.api.tc.v3.group(id=associated_group_id)

# Stage the association to be added upon indicator update
indicator.stage_associated_group(associated_group)
indicator.update()
```
