## Update Case

This snippet will update a case attribute in ThreatConnect.

```python
case = self.tcex.api.tc.v3.case(id=case_id)

case.model.name = case_name

# update the case in ThreatConnect
case.update()
```
## Update Case with Note

This snippet will update a case adding a note in ThreatConnect.

```python
case = self.tcex.api.tc.v3.case(id=case_id)

note = self.tcex.api.tc.v3.note(text=note_text)

case.stage_note(note)

# update the case in ThreatConnect
case.update()
```
