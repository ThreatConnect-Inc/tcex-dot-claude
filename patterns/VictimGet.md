## Get Victim by ID

This snippet will get a victim from ThreatConnect with the provided id.

```python
victim = self.tcex.api.tc.v3.victim(id=victim_id)
# to pull addition fields use the params argument
# (e.g., params={'fields': ['attributes']})
victim.get()
```
## Get Victim by name

This snippet will get victims from ThreatConnect using the provide name and owner. Using TqlOperator requires an additional import of `from tcex.api.tc.v3.tql.tql_operator import TqlOperator`.

```python
victims = self.tcex.api.tc.v3.victims(params={'owner': owner_name})

# IMPORTANT: Summary is just one of many fields that can be used to filter victims.
victims.filter.summary(TqlOperator.EQ, victim_name)

# WARNING:
#     this could return multiple victims depending on which filters are applied
for victim in victims:
    print(victim.model.dict(exclude_none=True))
```
## Get Victim by TQL

This snippet will retrieve one or more victim in ThreatConnect with the provided TQL.

```python
victims = self.tcex.api.tc.v3.victims()
victims.filter.tql.raw_tql = raw_tql  # e.g., f'summary EQ "{victim_name}"'

for victim in victims:
    print(victim.model.dict(exclude_none=True))
```
## Filter Victim

This snippet will show all of the filter options for a ThreatConnect victim. Using TqlOperator requires an additional import of `from tcex.api.tc.v3.tql.tql_operator import TqlOperator`.

```python
victims = self.tcex.api.tc.v3.victims()

victims.filter.asset_name(TqlOperator.EQ, asset_name)
victims.filter.asset_type(TqlOperator.EQ, asset_type)
victims.filter.asset_typename(TqlOperator.EQ, asset_typename)
victims.filter.attribute(TqlOperator.EQ, attribute)
victims.filter.description(TqlOperator.EQ, description)
victims.filter.has_all_tags(TqlOperator.EQ, has_all_tags)
victims.filter.has_attribute(TqlOperator.EQ, has_attribute)
victims.filter.has_group(TqlOperator.EQ, has_group)
victims.filter.has_indicator(TqlOperator.EQ, has_indicator)
victims.filter.has_security_label(TqlOperator.EQ, has_security_label)
victims.filter.has_tag(TqlOperator.EQ, has_tag)
victims.filter.has_victim(TqlOperator.EQ, has_victim)
victims.filter.has_victim_asset(TqlOperator.EQ, has_victim_asset)
victims.filter.id(TqlOperator.EQ, id)
victims.filter.name(TqlOperator.EQ, name)
victims.filter.nationality(TqlOperator.EQ, nationality)
victims.filter.organization(TqlOperator.EQ, organization)
victims.filter.owner(TqlOperator.EQ, owner)
victims.filter.owner_name(TqlOperator.EQ, owner_name)
victims.filter.security_label(TqlOperator.EQ, security_label)
victims.filter.sub_org(TqlOperator.EQ, sub_org)
victims.filter.summary(TqlOperator.EQ, summary)
victims.filter.tag(TqlOperator.EQ, tag)
victims.filter.tag_owner(TqlOperator.EQ, tag_owner)
victims.filter.tag_owner_name(TqlOperator.EQ, tag_owner_name)
victims.filter.work_location(TqlOperator.EQ, work_location)

for victim in victims:
    print(victim.model.dict())
```
