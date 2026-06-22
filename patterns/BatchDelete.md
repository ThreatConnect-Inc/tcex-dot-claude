## Batch Delete Group

This snippet will delete a group in ThreatConnect using the batch API feature.

```python
batch = self.tcex.api.tc.v2.batch(owner=owner_name, action='Delete')
batch.adversary(name=group_name)

# submit the batch job
batch_status = batch.submit_all()
```
## Batch Delete Indicator

This snippet will delete an indicator in ThreatConnect using the batch API feature.

```python
batch = self.tcex.api.tc.v2.batch(owner=owner_name, action='Delete')
batch.file(md5=md5)

# submit the batch job
batch_status = batch.submit_all()
```
