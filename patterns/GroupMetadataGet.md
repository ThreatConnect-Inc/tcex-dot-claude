## Get Group Attributes

This snippet will get a Group from ThreatConnect with nested attribute. However, the group will only have the first 1k attributes, which is typically more attributes than any TI object should have.

```python
group = self.tcex.api.tc.v3.group(id=group_id)
group.get(params={'fields': ['attributes']})

# get first 1k group attributes
for attribute in group.model.attributes.data or []:
    print(attribute.type, attribute.value)
```
## Get Group Attributes Iteration

This snippet will will iterate over all group attributes.

```python
group = self.tcex.api.tc.v3.group(id=group_id)

# iterate over all group attributes
for attribute in group.attributes:
    print(attribute.model.type, attribute.model.value)
```
## Get Group Security Labels

This snippet will get a Group from ThreatConnect with nested security labels. However, the group will only have the first 1k security labels, which is typically more security labels than any TI object should have.

```python
group = self.tcex.api.tc.v3.group(id=group_id)
group.get(params={'fields': ['securityLabels']})

# get first 1k group security labels
for security_label in group.model.security_labels.data or []:
    print(security_label.name)
```
## Get Group Security Label Iteration

This snippet will will iterate over all group security labels.

```python
group = self.tcex.api.tc.v3.group(id=group_id)

# iterate over all group security labels
for security_label in group.security_labels:
    print(security_label.model.name)
```
## Get Group Tags

This snippet will get a Group from ThreatConnect with nested tags. However, the group will only have the first 1k tags, which is typically more tags than any TI object should have.

```python
group = self.tcex.api.tc.v3.group(id=group_id)
group.get(params={'fields': ['tags']})

# get first 1k group tags
for tag in group.model.tags.data or []:
    print(tag.name)
```
## Get Group Tags Iteration

This snippet will will iterate over all group tags.

```python
group = self.tcex.api.tc.v3.group(id=group_id)

# iterate over all group tags
for tag in group.tags:
    print(tag.model.name)
```
