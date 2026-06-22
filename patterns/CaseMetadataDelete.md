## Delete Artifact from a Case

This snippet will delete a artifact in ThreatConnect.

```python
case = self.tcex.api.tc.v3.case(id=case_id)

for artifact in case.artifacts:
    if artifact.model.summary == artifact_summary:
        # IMPORTANT:
        #     This will delete all case artifacts with the provided
        #     summary from the case
        artifact.delete()
```
## Delete Case Attribute by Type

This snippet will delete an attribute on a case in ThreatConnect with the provided case id and attribute type.

```python
case = self.tcex.api.tc.v3.case(id=case_id)
for attribute in case.attributes:
    if attribute.model.type == 'Description':
        attribute.delete()
```
## Delete Case Attribute by Value

This snippet will delete an attribute on a case in ThreatConnect with the provided case id and attribute value.

```python
case = self.tcex.api.tc.v3.case(id=case_id)
for attribute in case.attributes:
    if attribute.model.value == 'An example description attribute':
        attribute.delete()
```
## Delete Note from a Case

This snippet will delete a note in ThreatConnect.

```python
case = self.tcex.api.tc.v3.case(id=case_id)

for note in case.notes:
    if note.model.id == note_id:
        note.delete()
```
## Delete Task from a Case

This snippet will delete a task in ThreatConnect.

```python
case = self.tcex.api.tc.v3.case(id=case_id)

for task in case.tasks:
    # IMPORTANT:
    #     This will delete all case tasks with provided name from the case
    if task.model.name == task_name:
        task.delete()
```
## Remove Tag from Case

This snippet will remove a tag from a case in ThreatConnect.

```python
case = self.tcex.api.tc.v3.case(id=case_id)

for tag in case.tags:
    if tag.model.name == tag_name:  # e.g. "Example Tag"
        # WARNING:
        #    the "remove()" method will remove the tag from the case
        #    the "delete()" method will remove the tag from the system
        tag.remove()
```
