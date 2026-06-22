## Update Group

This snippet will update a group attribute in ThreatConnect.

```python
group = self.tcex.api.tc.v3.group(id=group_id)

# update the group name
# Note:
#   name is just one of the many properties that can be updated
group.model.name = group_name

# update the group in ThreatConnect
group.update()
```
