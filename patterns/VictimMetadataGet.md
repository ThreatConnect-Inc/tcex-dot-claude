## Get Victim Assets

This snippet will get a Victim from ThreatConnect with nested victim assets. However, the victim will only have the first 1k assets, which is typically more assets than any TI object should have.

```python
victim = self.tcex.api.tc.v3.victim(id=victim_id)

# iterate over all victim tags
for victim_asset in victim.model.assets.data or []:
    print(victim_asset.type)
```
## Get Victim Assets Iteration

This snippet will will iterate over all victim assets.

```python
victim = self.tcex.api.tc.v3.victim(id=victim_id)

# iterate over all victim tags
for victim_asset in victim.victim_assets:
    print(victim_asset.model.type)
```
## Get Victim Attributes

This snippet will get a Victim from ThreatConnect with nested attribute. However, the victim will only have the first 1k attributes, which is typically more attributes than any TI object should have.

```python
victim = self.tcex.api.tc.v3.victim(id=victim_id)
victim.get(params={'fields': ['attributes']})

# get first 1k victim attributes
for attribute in victim.model.attributes.data or []:
    print(attribute.type, attribute.value)
```
## Get Victim Attributes Iteration

This snippet will will iterate over all victim attributes.

```python
victim = self.tcex.api.tc.v3.victim(id=victim_id)

# iterate over all victim attributes
for attribute in victim.attributes:
    print(attribute.model.type, attribute.model.value)
```
## Get Victim Security Labels

This snippet will get a Victim from ThreatConnect with nested security labels. However, the victim will only have the first 1k security labels, which is typically more security labels than any TI object should have.

```python
victim = self.tcex.api.tc.v3.victim(id=victim_id)
victim.get(params={'fields': ['securityLabels']})

# get first 1k victim security labels
for security_label in victim.model.security_labels.data or []:
    print(security_label.name)
```
## Get Victim Security Label Iteration

This snippet will will iterate over all victim security labels.

```python
victim = self.tcex.api.tc.v3.victim(id=victim_id)

# iterate over all victim security labels
for security_label in victim.security_labels:
    print(security_label.model.name)
```
## Get Victim Tags

This snippet will get a Victim from ThreatConnect with nested tags. However, the victim will only have the first 1k tags, which is typically more tags than any TI object should have.

```python
victim = self.tcex.api.tc.v3.victim(id=victim_id)
victim.get(params={'fields': ['tags']})

# get first 1k victim tags
for tag in victim.model.tags.data or []:
    print(tag.name)
```
## Get Victim Tags Iteration

This snippet will will iterate over all victim tags.

```python
victim = self.tcex.api.tc.v3.victim(id=victim_id)

# iterate over all victim tags
for tag in victim.tags:
    print(tag.model.name)
```
