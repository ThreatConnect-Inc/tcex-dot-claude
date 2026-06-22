## Delete Case by ID

This snippet will delete a case in ThreatConnect with the provided id.

```python
case = self.tcex.api.tc.v3.case(id=case_id)
case.delete()
```
## Delete Case by Name

This snippet will delete a case in ThreatConnect with the provided name. Using TqlOperator requires an additional import of `from tcex.api.tc.v3.tql.tql_operator import TqlOperator`.

```python
cases = self.tcex.api.tc.v3.cases()

cases.filter.name(TqlOperator.EQ, case_name)
cases.filter.owner_name(TqlOperator.EQ, owner_name)

# WARNING:
#     Depending on the filters provided it is not guaranteed that only one case
#     will be returned. This could delete multiple cases.
for case in cases:
    case.delete()
```
## Delete Case by TQL

This snippet will delete one or more case in ThreatConnect with the provided TQL.

```python
cases = self.tcex.api.tc.v3.cases()
cases.filter.tql.raw_tql = raw_tql  # e.g., f'name EQ "{case_name}"'

# WARNING:
#     this will delete all cases returned by the TQL
for case in cases:
    case.delete()
```
