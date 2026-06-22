## Delete Victim by ID

This snippet will delete a victim in ThreatConnect with the provided id.

```python
victim = self.tcex.api.tc.v3.victim(id=victim_id)
victim.delete()
```
## Delete Victim by name

This snippet will delete a victim in ThreatConnect with the provided name. Using TqlOperator requires an additional import of `from tcex.api.tc.v3.tql.tql_operator import TqlOperator`.

```python
victims = self.tcex.api.tc.v3.victims()

# IMPORTANT: Name is just one of many fields that can be used to filter victims.
victims.filter.name(TqlOperator.EQ, victim_name)

# WARNING:
#     Depending on the filters provided it is not guaranteed that only one victim
#     will be returned. This could delete multiple victims.
for victim in victims:
    # Owner is a optional parameter to specify the owner of the victim to delete.
    victim.delete(params={'owner': owner_name})
```
## Delete Victim by TQL

This snippet will delete one or more victim in ThreatConnect with the provided TQL.

```python
victims = self.tcex.api.tc.v3.victims()
victims.filter.tql.raw_tql = raw_tql  # e.g., f'summary EQ "{victim_name}"'

# WARNING:
#     this will delete all victims returned by the TQL
for victim in victims:
    victim.delete()
```
