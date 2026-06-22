## Get Indicator by ID

This snippet will get an indicator from ThreatConnect with the provided id.

```python
indicator = self.tcex.api.tc.v3.indicator(id=indicator_id)
# to pull addition fields use the params argument
# (e.g., params={'fields': ['attributes']})
indicator.get()
```
## Get Indicator by summary

This snippet will get an indicator from ThreatConnect with the provided summary and owner name.

```python
indicator = self.tcex.api.tc.v3.indicator(summary=indicator_summary)
indicator.get(params={'owner': owner_name})
```
## Get Indicator by TQL

This snippet will retrieve one or more indicator in ThreatConnect with the provided TQL.

```python
indicators = self.tcex.api.tc.v3.indicators()
indicators.filter.tql.raw_tql = raw_tql  # e.g., f'summary EQ "{indicator_summary}"'

for indicator in indicators:
    print(indicator.model.dict(exclude_none=True))
```
## Filter Indicator

This snippet will show all of the filter options for a ThreatConnect indicator. Using TqlOperator requires an additional import of `from tcex.api.tc.v3.tql.tql_operator import TqlOperator`.

```python
indicators = self.tcex.api.tc.v3.indicators()

indicators.filter.active_locked(TqlOperator.EQ, active_locked)
indicators.filter.address_asn(TqlOperator.EQ, address_asn)
indicators.filter.address_cidr(TqlOperator.EQ, address_cidr)
indicators.filter.address_city(TqlOperator.EQ, address_city)
indicators.filter.address_country_code(TqlOperator.EQ, address_country_code)
indicators.filter.address_country_name(TqlOperator.EQ, address_country_name)
indicators.filter.address_ip_val(TqlOperator.EQ, address_ip_val)
indicators.filter.address_is_ipv6(TqlOperator.EQ, address_is_ipv6)
indicators.filter.address_registering_org(TqlOperator.EQ, address_registering_org)
indicators.filter.address_state(TqlOperator.EQ, address_state)
indicators.filter.address_timezone(TqlOperator.EQ, address_timezone)
indicators.filter.associated_group(TqlOperator.EQ, associated_group)
indicators.filter.attribute(TqlOperator.EQ, attribute)
indicators.filter.common_id(TqlOperator.EQ, common_id)
indicators.filter.confidence(TqlOperator.EQ, confidence)
indicators.filter.date_added(TqlOperator.EQ, date_added)
indicators.filter.description(TqlOperator.EQ, description)
indicators.filter.dt_last_updated(TqlOperator.EQ, dt_last_updated)
indicators.filter.dt_malware_score(TqlOperator.EQ, dt_malware_score)
indicators.filter.dt_overall_score(TqlOperator.EQ, dt_overall_score)
indicators.filter.dt_phishing_score(TqlOperator.EQ, dt_phishing_score)
indicators.filter.dt_spam_score(TqlOperator.EQ, dt_spam_score)
indicators.filter.dt_status(TqlOperator.EQ, dt_status)
indicators.filter.external_date_added(TqlOperator.EQ, external_date_added)
indicators.filter.external_date_expires(TqlOperator.EQ, external_date_expires)
indicators.filter.external_last_modified(TqlOperator.EQ, external_last_modified)
indicators.filter.false_positive_count(TqlOperator.EQ, false_positive_count)
indicators.filter.file_size(TqlOperator.EQ, file_size)
indicators.filter.first_seen(TqlOperator.EQ, first_seen)
indicators.filter.has_all_tags(TqlOperator.EQ, has_all_tags)
indicators.filter.has_artifact(TqlOperator.EQ, has_artifact)
indicators.filter.has_attribute(TqlOperator.EQ, has_attribute)
indicators.filter.has_case(TqlOperator.EQ, has_case)
indicators.filter.has_custom_association(TqlOperator.EQ, has_custom_association)
indicators.filter.has_group(TqlOperator.EQ, has_group)
indicators.filter.has_indicator(TqlOperator.EQ, has_indicator)
indicators.filter.has_intel_requirement(TqlOperator.EQ, has_intel_requirement)
indicators.filter.has_security_label(TqlOperator.EQ, has_security_label)
indicators.filter.has_tag(TqlOperator.EQ, has_tag)
indicators.filter.has_victim(TqlOperator.EQ, has_victim)
indicators.filter.has_victim_asset(TqlOperator.EQ, has_victim_asset)
indicators.filter.host_dns_active(TqlOperator.EQ, host_dns_active)
indicators.filter.host_whois_active(TqlOperator.EQ, host_whois_active)
indicators.filter.id(TqlOperator.EQ, id)
indicators.filter.indicator_active(TqlOperator.EQ, indicator_active)
indicators.filter.last_false_positive(TqlOperator.EQ, last_false_positive)
indicators.filter.last_modified(TqlOperator.EQ, last_modified)
indicators.filter.last_observed(TqlOperator.EQ, last_observed)
indicators.filter.last_seen(TqlOperator.EQ, last_seen)
indicators.filter.observation_count(TqlOperator.EQ, observation_count)
indicators.filter.owner(TqlOperator.EQ, owner)
indicators.filter.owner_name(TqlOperator.EQ, owner_name)
indicators.filter.rating(TqlOperator.EQ, rating)
indicators.filter.risk_iq_classification(TqlOperator.EQ, risk_iq_classification)
indicators.filter.risk_iq_reputation_score(TqlOperator.EQ, risk_iq_reputation_score)
indicators.filter.security_label(TqlOperator.EQ, security_label)
indicators.filter.source(TqlOperator.EQ, source)
indicators.filter.summary(TqlOperator.EQ, summary)
indicators.filter.tag(TqlOperator.EQ, tag)
indicators.filter.tag_owner(TqlOperator.EQ, tag_owner)
indicators.filter.tag_owner_name(TqlOperator.EQ, tag_owner_name)
indicators.filter.threat_assess_score(TqlOperator.EQ, threat_assess_score)
indicators.filter.type(TqlOperator.EQ, type)
indicators.filter.type_name(TqlOperator.EQ, type_name)
indicators.filter.value1(TqlOperator.EQ, value1)
indicators.filter.value2(TqlOperator.EQ, value2)
indicators.filter.value3(TqlOperator.EQ, value3)
indicators.filter.vt_last_updated(TqlOperator.EQ, vt_last_updated)
indicators.filter.vt_malicious_count(TqlOperator.EQ, vt_malicious_count)

for indicator in indicators:
    print(indicator.model.dict())
```
