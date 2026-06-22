## Create Group

This snippet will create a group in ThreatConnect with the provided name and type.

```python
group = self.tcex.api.tc.v3.group(
    name=group_name,  # e.g., MyAdversary
    type=group_type,  # e.g., Adversary
)

# create group in ThreatConnect
group.create(params={'owner': owner_name})
```
## Create Group with Attribute

This snippet will create a group in ThreatConnect with the provided name, type, and attribute.

```python
group = self.tcex.api.tc.v3.group(
    name=group_name,  # e.g., MyAdversary
    type=group_type,  # e.g., Adversary
)

# stage attribute
attribute = self.tcex.api.tc.v3.group_attribute(
    type=attribute_type,  # e.g., Description
    value=attribute_value,  # e.g., An example description attribute.
)
group.stage_attribute(attribute)

# create group in ThreatConnect
group.create(params={'owner': owner_name})
```
## Create Group with Security Label

This snippet will create a group in ThreatConnect with the provided name, type, and security label.

```python
group = self.tcex.api.tc.v3.group(
    name=group_name,  # e.g., MyAdversary
    type=group_type,  # e.g., Adversary
)

# stage security label
security_label = self.tcex.api.tc.v3.security_label(name=label_name)  # e.g., TLP:WHITE
group.stage_security_label(security_label)

# create group in ThreatConnect
group.create(params={'owner': owner_name})
```
## Create Group with Tag

This snippet will create a group in ThreatConnect with the provided name, type, and tag.

```python
group = self.tcex.api.tc.v3.group(
    name=group_name,  # e.g., MyAdversary
    type=group_type,  # e.g., Adversary
)

# stage tag
tag = self.tcex.api.tc.v3.tag(name=tag_name)
group.stage_tag(tag)

# create group in ThreatConnect
group.create(params={'owner': owner_name})
```
## Create Malware Document

This snippet will create a document in ThreatConnect with the provided name and type. This document will be marked as malware with the provided password.

```python
group = self.tcex.api.tc.v3.group(
    file_name=file_name,  # e.g., malware_example.zip
    malware=malware,  # e.g., True
    password=password,  # e.g., TCInfected
    name=group_name,  # e.g., MyAdversary
    type=group_type,  # e.g., Document
)

# create group in ThreatConnect
group.create(params={'owner': owner_name})

# upload file content
group.upload(file_content, params={'updateIfExists': True})
```
