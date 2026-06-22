## Get Group by ID

This snippet will get a group from ThreatConnect with the provided id.

```python
group = self.tcex.api.tc.v3.group(id=group_id)
# to pull addition fields use the params argument
# (e.g., params={'fields': ['attributes']})
group.get()
```
## Get Group by name

This snippet will get groups from ThreatConnect using the provide name and owner. Using TqlOperator requires an additional import of `from tcex.api.tc.v3.tql.tql_operator import TqlOperator`.

```python
groups = self.tcex.api.tc.v3.groups(params={'owner': owner_name})

# IMPORTANT: Name is just one of many fields that can be used to filter groups.
groups.filter.summary(TqlOperator.EQ, group_name)

# WARNING:
#     group names are NOT guaranteed to be unique, this could return multiple groups
for group in groups:
    print(group.model.dict(exclude_none=True))
```
## Get Group by TQL

This snippet will retrieve one or more group in ThreatConnect with the provided TQL.

```python
groups = self.tcex.api.tc.v3.groups()
groups.filter.tql.raw_tql = raw_tql  # e.g., f'summary EQ "{group_name}"'

for group in groups:
    print(group.model.dict(exclude_none=True))
```
## Filter Group

This snippet will show all of the filter options for a ThreatConnect group. Using TqlOperator requires an additional import of `from tcex.api.tc.v3.tql.tql_operator import TqlOperator`.

```python
groups = self.tcex.api.tc.v3.groups()

groups.filter.associated_indicator(TqlOperator.EQ, associated_indicator)
groups.filter.attribute(TqlOperator.EQ, attribute)
groups.filter.child_group(TqlOperator.EQ, child_group)
groups.filter.created_by(TqlOperator.EQ, created_by)
groups.filter.date_added(TqlOperator.EQ, date_added)
groups.filter.document_date_added(TqlOperator.EQ, document_date_added)
groups.filter.document_filename(TqlOperator.EQ, document_filename)
groups.filter.document_filesize(TqlOperator.EQ, document_filesize)
groups.filter.document_status(TqlOperator.EQ, document_status)
groups.filter.document_type(TqlOperator.EQ, document_type)
groups.filter.downvote_count(TqlOperator.EQ, downvote_count)
groups.filter.email_date(TqlOperator.EQ, email_date)
groups.filter.email_from(TqlOperator.EQ, email_from)
groups.filter.email_score(TqlOperator.EQ, email_score)
groups.filter.email_score_includes_body(TqlOperator.EQ, email_score_includes_body)
groups.filter.email_subject(TqlOperator.EQ, email_subject)
groups.filter.event_date(TqlOperator.EQ, event_date)
groups.filter.event_type(TqlOperator.EQ, event_type)
groups.filter.external_date_added(TqlOperator.EQ, external_date_added)
groups.filter.external_date_expires(TqlOperator.EQ, external_date_expires)
groups.filter.external_last_modified(TqlOperator.EQ, external_last_modified)
groups.filter.first_seen(TqlOperator.EQ, first_seen)
groups.filter.generated_report(TqlOperator.EQ, generated_report)
groups.filter.has_all_tags(TqlOperator.EQ, has_all_tags)
groups.filter.has_artifact(TqlOperator.EQ, has_artifact)
groups.filter.has_attribute(TqlOperator.EQ, has_attribute)
groups.filter.has_case(TqlOperator.EQ, has_case)
groups.filter.has_group(TqlOperator.EQ, has_group)
groups.filter.has_indicator(TqlOperator.EQ, has_indicator)
groups.filter.has_intel_query(TqlOperator.EQ, has_intel_query)
groups.filter.has_intel_requirement(TqlOperator.EQ, has_intel_requirement)
groups.filter.has_security_label(TqlOperator.EQ, has_security_label)
groups.filter.has_tag(TqlOperator.EQ, has_tag)
groups.filter.has_victim(TqlOperator.EQ, has_victim)
groups.filter.has_victim_asset(TqlOperator.EQ, has_victim_asset)
groups.filter.id(TqlOperator.EQ, id)
groups.filter.insights(TqlOperator.EQ, insights)
groups.filter.is_group(TqlOperator.EQ, is_group)
groups.filter.last_modified(TqlOperator.EQ, last_modified)
groups.filter.last_seen(TqlOperator.EQ, last_seen)
groups.filter.owner(TqlOperator.EQ, owner)
groups.filter.owner_name(TqlOperator.EQ, owner_name)
groups.filter.parent_group(TqlOperator.EQ, parent_group)
groups.filter.security_label(TqlOperator.EQ, security_label)
groups.filter.signature_date_added(TqlOperator.EQ, signature_date_added)
groups.filter.signature_filename(TqlOperator.EQ, signature_filename)
groups.filter.signature_type(TqlOperator.EQ, signature_type)
groups.filter.status(TqlOperator.EQ, status)
groups.filter.summary(TqlOperator.EQ, summary)
groups.filter.tag(TqlOperator.EQ, tag)
groups.filter.tag_owner(TqlOperator.EQ, tag_owner)
groups.filter.tag_owner_name(TqlOperator.EQ, tag_owner_name)
groups.filter.task_assignee(TqlOperator.EQ, task_assignee)
groups.filter.task_assignee_pseudo(TqlOperator.EQ, task_assignee_pseudo)
groups.filter.task_date_added(TqlOperator.EQ, task_date_added)
groups.filter.task_due_date(TqlOperator.EQ, task_due_date)
groups.filter.task_escalated(TqlOperator.EQ, task_escalated)
groups.filter.task_escalation_date(TqlOperator.EQ, task_escalation_date)
groups.filter.task_last_modified(TqlOperator.EQ, task_last_modified)
groups.filter.task_overdue(TqlOperator.EQ, task_overdue)
groups.filter.task_reminded(TqlOperator.EQ, task_reminded)
groups.filter.task_reminder_date(TqlOperator.EQ, task_reminder_date)
groups.filter.task_status(TqlOperator.EQ, task_status)
groups.filter.type(TqlOperator.EQ, type)
groups.filter.type_name(TqlOperator.EQ, type_name)
groups.filter.upvote_count(TqlOperator.EQ, upvote_count)
groups.filter.victim_asset(TqlOperator.EQ, victim_asset)

for group in groups:
    print(group.model.dict())
```
