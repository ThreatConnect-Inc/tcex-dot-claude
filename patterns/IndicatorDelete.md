## Delete Indicator by ID

This snippet will delete an indicator in ThreatConnect with the provided id.

```python
indicator = self.tcex.api.tc.v3.indicator(id=indicator_id)
indicator.delete()
```
## Delete Indicator by Summary

This snippet will delete an indicator in ThreatConnect with the provided summary and owner name.

```python
indicator = self.tcex.api.tc.v3.indicator(summary=indicator_summary)
indicator.delete(params={'owner': owner_name})
```
## Delete Indicator by TQL

This snippet will delete one or more indicator in ThreatConnect with the provided TQL.

```python
indicators = self.tcex.api.tc.v3.indicators()
indicators.filter.tql.raw_tql = raw_tql  # e.g., f'summary EQ "{indicator_summary}"'

# WARNING:
#     this will delete all indicators returned by the TQL
for indicator in indicators:
    indicator.delete()
```
