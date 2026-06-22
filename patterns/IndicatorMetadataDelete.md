## Delete Indicator Attribute by Type

This snippet will delete an attribute on an indicator in ThreatConnect with the provided indicator id and attribute type.

```python
indicator = self.tcex.api.tc.v3.indicator(id=indicator_id)

# WARNING: this will delete all attributes of this type
for attribute in indicator.attributes:
    if attribute.model.type == 'Description':
        attribute.delete()
```
## Delete Indicator Attribute by Value

This snippet will delete an attribute on an indicator in ThreatConnect with the provided indicator id and attribute value.

```python
indicator = self.tcex.api.tc.v3.indicator(id=indicator_id)

# WARNING: this will delete all attributes with this value
for attribute in indicator.attributes:
    if attribute.model.value == 'An example description attribute':
        attribute.delete()
```
## Remove Security Label from Indicator

This snippet will remove a security label from an indicator in ThreatConnect.

```python
indicator = self.tcex.api.tc.v3.indicator(id=indicator_id)

for security_label in indicator.security_labels:
    if security_label.model.name == label_name:  # e.g. "TLP:WHITE"
        # WARNING:
        #    the "remove()" method will remove the security label from the indicator
        #    the "delete()" method will remove the security label from the system
        security_label.remove()
```
## Remove Tag from Indicator

This snippet will remove a tag from an indicator in ThreatConnect.

```python
indicator = self.tcex.api.tc.v3.indicator(id=indicator_id)

for tag in indicator.tags:
    if tag.model.name == tag_name:  # e.g. "Example Tag"
        # WARNING:
        #    the "remove()" method will remove the tag from the indicator
        #    the "delete()" method will remove the tag from the system
        tag.remove()
```
