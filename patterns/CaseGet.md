## Get Case by ID

This snippet will get a case from ThreatConnect with the provided id.

```python
case = self.tcex.api.tc.v3.case(id=case_id)
# to pull addition fields use the params argument
# (e.g., params={'fields': ['attributes']})
case.get()
```
## Get Case by name

This snippet will get cases from ThreatConnect using the provide name and owner. Using TqlOperator requires an additional import of `from tcex.api.tc.v3.tql.tql_operator import TqlOperator`.

```python
cases = self.tcex.api.tc.v3.cases()

cases.filter.name(TqlOperator.EQ, case_name)
cases.filter.owner_name(TqlOperator.EQ, owner_name)

for case in cases:
    print(case.model.dict(exclude_none=True))
```
## Get Case by TQL

This snippet will retrieve one or more case in ThreatConnect with the provided TQL.

```python
cases = self.tcex.api.tc.v3.cases()
cases.filter.tql.raw_tql = raw_tql  # e.g., f'name EQ "{case_name}"'

for case in cases:
    print(case.model.dict(exclude_none=True))
```
## Filter Case

This snippet will show all of the filter options for a ThreatConnect case. Using TqlOperator requires an additional import of `from tcex.api.tc.v3.tql.tql_operator import TqlOperator`.

```python
cases = self.tcex.api.tc.v3.cases()

cases.filter.assigned_to_user_or_group(TqlOperator.EQ, assigned_to_user_or_group)
cases.filter.assignee_name(TqlOperator.EQ, assignee_name)
cases.filter.attribute(TqlOperator.EQ, attribute)
cases.filter.cal_score(TqlOperator.EQ, cal_score)
cases.filter.case_close_date(TqlOperator.EQ, case_close_date)
cases.filter.case_close_time(TqlOperator.EQ, case_close_time)
cases.filter.case_close_user(TqlOperator.EQ, case_close_user)
cases.filter.case_detection_time(TqlOperator.EQ, case_detection_time)
cases.filter.case_detection_user(TqlOperator.EQ, case_detection_user)
cases.filter.case_occurrence_time(TqlOperator.EQ, case_occurrence_time)
cases.filter.case_occurrence_user(TqlOperator.EQ, case_occurrence_user)
cases.filter.case_open_date(TqlOperator.EQ, case_open_date)
cases.filter.case_open_time(TqlOperator.EQ, case_open_time)
cases.filter.case_open_user(TqlOperator.EQ, case_open_user)
cases.filter.created_by(TqlOperator.EQ, created_by)
cases.filter.created_by_id(TqlOperator.EQ, created_by_id)
cases.filter.date_added(TqlOperator.EQ, date_added)
cases.filter.description(TqlOperator.EQ, description)
cases.filter.has_all_tags(TqlOperator.EQ, has_all_tags)
cases.filter.has_artifact(TqlOperator.EQ, has_artifact)
cases.filter.has_case(TqlOperator.EQ, has_case)
cases.filter.has_group(TqlOperator.EQ, has_group)
cases.filter.has_indicator(TqlOperator.EQ, has_indicator)
cases.filter.has_note(TqlOperator.EQ, has_note)
cases.filter.has_tag(TqlOperator.EQ, has_tag)
cases.filter.has_task(TqlOperator.EQ, has_task)
cases.filter.has_workflow_template(TqlOperator.EQ, has_workflow_template)
cases.filter.id(TqlOperator.EQ, id)
cases.filter.id_as_string(TqlOperator.EQ, id_as_string)
cases.filter.last_updated(TqlOperator.EQ, last_updated)
cases.filter.missing_artifact_count(TqlOperator.EQ, missing_artifact_count)
cases.filter.name(TqlOperator.EQ, name)
cases.filter.owner(TqlOperator.EQ, owner)
cases.filter.owner_name(TqlOperator.EQ, owner_name)
cases.filter.resolution(TqlOperator.EQ, resolution)
cases.filter.severity(TqlOperator.EQ, severity)
cases.filter.status(TqlOperator.EQ, status)
cases.filter.tag(TqlOperator.EQ, tag)
cases.filter.target_id(TqlOperator.EQ, target_id)
cases.filter.target_type(TqlOperator.EQ, target_type)
cases.filter.threat_assess_score(TqlOperator.EQ, threat_assess_score)
cases.filter.type_name(TqlOperator.EQ, type_name)
cases.filter.xid(TqlOperator.EQ, xid)

for case in cases:
    print(case.model.dict())
```
