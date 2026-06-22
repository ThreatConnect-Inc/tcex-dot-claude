## Get Case Artifacts

This snippet will get a Case from ThreatConnect with nested artifacts. However, the case will only have the first 1k artifacts, which is typically more artifacts than any TI object should have.

```python
case = self.tcex.api.tc.v3.case(id=case_id)
case.get(params={'fields': ['artifacts']})

# get first 1k case notes
for artifact in case.model.artifacts.data or []:
    print(artifact.summary)
```
## Get Case Artifacts Iteration

This snippet will will iterate over all case artifacts.

```python
case = self.tcex.api.tc.v3.case(id=case_id)

# iterate over all case artifacts
for artifact in case.artifacts:
    print(artifact.model.summary)
```
## Get Case Attributes

This snippet will get a Case from ThreatConnect with nested attribute. However, the case will only have the first 1k attributes, which is typically more attributes than any TI object should have.

```python
case = self.tcex.api.tc.v3.case(id=case_id)
case.get(params={'fields': ['attributes']})

# get first 1k case attributes
for attribute in case.model.attributes.data or []:
    print(attribute.type, attribute.value)
```
## Get Case Attributes Iteration

This snippet will will iterate over all case attributes.

```python
case = self.tcex.api.tc.v3.case(id=case_id)

# iterate over all case attributes
for attribute in case.attributes:
    print(attribute.model.type, attribute.model.value)
```
## Get Case Notes

This snippet will get a Case from ThreatConnect with nested notes. However, the case will only have the first 1k notes, which is typically more notes than any TI object should have.

```python
case = self.tcex.api.tc.v3.case(id=case_id)
case.get(params={'fields': ['notes']})

# get first 1k case notes
for note in case.model.notes.data or []:
    print(note.text)
```
## Get Case Notes Iteration

This snippet will will iterate over all case notes.

```python
case = self.tcex.api.tc.v3.case(id=case_id)

# iterate over all case notes
for note in case.notes:
    print(note.model.text)
```
## Get Case Tags

This snippet will get a Case from ThreatConnect with nested tags. However, the case will only have the first 1k tags, which is typically more tags than any TI object should have.

```python
case = self.tcex.api.tc.v3.case(id=case_id)
case.get(params={'fields': ['tags']})

# get first 1k case tags
for tag in case.model.tags.data or []:
    print(tag.name)
```
## Get Case Tags Iteration

This snippet will will iterate over all case tags.

```python
case = self.tcex.api.tc.v3.case(id=case_id)

# iterate over all case tags
for tag in case.tags:
    print(tag.model.name)
```
## Get Case Tasks

This snippet will get a Case from ThreatConnect with nested tasks. However, the case will only have the first 1k tasks, which is typically more tasks than any TI object should have.

```python
case = self.tcex.api.tc.v3.case(id=case_id)
case.get(params={'fields': ['tasks']})

# get first 1k case tasks
for task in case.model.tasks.data or []:
    print(task.name)
```
## Get Case Tasks Iteration

This snippet will will iterate over all case tasks.

```python
case = self.tcex.api.tc.v3.case(id=case_id)

# iterate over all case tasks
for task in case.tasks:
    print(task.model.name)
```
