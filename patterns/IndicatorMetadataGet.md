## Get Indicator Attributes

This snippet will get a Indicator from ThreatConnect with nested attribute. However, the indicator will only have the first 1k attributes, which is typically more attributes than any TI object should have.

```python
indicator = self.tcex.api.tc.v3.indicator(id=indicator_id)
indicator.get(params={'fields': ['attributes']})

# get first 1k indicator attributes
for attribute in indicator.model.attributes.data or []:
    print(attribute.type, attribute.value)
```
## Get Indicator Attributes Iteration

This snippet will will iterate over all indicator attributes.

```python
indicator = self.tcex.api.tc.v3.indicator(id=indicator_id)

# iterate over all indicator attributes
for attribute in indicator.attributes:
    print(attribute.model.type, attribute.model.value)
```
## Get Indicator Security Labels

This snippet will get a Indicator from ThreatConnect with nested security labels. However, the indicator will only have the first 1k security labels, which is typically more security labels than any TI object should have.

```python
indicator = self.tcex.api.tc.v3.indicator(id=indicator_id)
indicator.get(params={'fields': ['securityLabels']})

# get first 1k indicator security labels
for security_label in indicator.model.security_labels.data or []:
    print(security_label.name)
```
## Get Indicator Security Label Iteration

This snippet will will iterate over all indicator security labels.

```python
indicator = self.tcex.api.tc.v3.indicator(id=indicator_id)

# iterate over all indicator security labels
for security_label in indicator.security_labels:
    print(security_label.model.name)
```
## Get Indicator Tags

This snippet will get a Indicator from ThreatConnect with nested tags. However, the indicator will only have the first 1k tags, which is typically more tags than any TI object should have.

```python
indicator = self.tcex.api.tc.v3.indicator(id=indicator_id)
indicator.get(params={'fields': ['tags']})

# get first 1k indicator tags
for tag in indicator.model.tags.data or []:
    print(tag.name)
```
## Get Indicator Tags Iteration

This snippet will will iterate over all indicator tags.

```python
indicator = self.tcex.api.tc.v3.indicator(id=indicator_id)

# iterate over all indicator tags
for tag in indicator.tags:
    print(tag.model.name)
```
