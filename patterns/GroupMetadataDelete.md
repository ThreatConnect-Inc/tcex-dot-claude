## Delete Group Attribute by Type

This snippet will delete an attribute on a group in ThreatConnect with the provided group id and attribute type.

```python
group = self.tcex.api.tc.v3.group(id=group_id)
for attribute in group.attributes:
    if attribute.model.type == 'Description':
        attribute.delete()
```
## Delete Group Attribute by Value

This snippet will delete an attribute on a group in ThreatConnect with the provided group id and attribute value.

```python
group = self.tcex.api.tc.v3.group(id=group_id)
for attribute in group.attributes:
    if attribute.model.value == 'An example description attribute':
        attribute.delete()
```
## Remove Security Label from Group

This snippet will remove a security label from a group in ThreatConnect.

```python
group = self.tcex.api.tc.v3.group(id=group_id)

for security_label in group.security_labels:
    if security_label.model.name == label_name:  # e.g. "TLP:WHITE"
        # WARNING:
        #    the "remove()" method will remove the security label from the group
        #    the "delete()" method will remove the security label from the system
        security_label.remove()
```
## Remove Tag from Group

This snippet will remove a tag from a group in ThreatConnect.

```python
group = self.tcex.api.tc.v3.group(id=group_id)

for tag in group.tags:
    if tag.model.name == tag_name:  # e.g. "Example Tag"
        # WARNING:
        #    the "remove()" method will remove the tag from the group
        #    the "delete()" method will remove the tag from the system
        tag.remove()
```
