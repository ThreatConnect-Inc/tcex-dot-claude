## Update Indicator

This snippet will update an indicator in ThreatConnect.

```python
indicator = self.tcex.api.tc.v3.indicator(id=indicator_id)

# update the indicator rating
indicator.model.rating = rating

# update the indicator in ThreatConnect
indicator.update()
```
