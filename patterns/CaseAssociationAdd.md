## Add a Case to Group Association

This snippet will add a case to group association.

```python
case = self.tcex.api.tc.v3.case(id=case_id)
associated_group = self.tcex.api.tc.v3.group(id=associated_group_id)

# Stage the association to be added upon case update
case.stage_associated_group(associated_group)
case.update()
```
