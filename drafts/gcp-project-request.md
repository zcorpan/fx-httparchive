# Draft: GCP project request bug (not filed)

Template: https://docs.telemetry.mozilla.org/cookbooks/gcp-projects.html

Before filing: fill in the Data Engineering contact and needinfo them, and needinfo a member of Data SRE (external data import).

[Prefilled bug form](https://bugzilla.mozilla.org/enter_bug.cgi?product=Data+Platform+and+Tools&component=General&bug_type=task&short_desc=New+GCP+Project+Request%3A+fx-httparchive-dev&status_whiteboard=%5Bgcp-project-request%5D&comment=GCP-compatible+project+name%3A+fx-httparchive-dev%0ALDAP+of+people+who+require+administrative+privileges+for+this+project%3A+spieters%40mozilla.com%0AProject+timeline%3A+6+months%2C+2027-01+to+2027-06%0AApproximate+budget+for+this+project%3A+up+to+%241500+total+%28I+expect+~%24110-220%2Fmonth%29%0AWhether+this+project+will+be+used+to+import+external+data+into+GCP%2C+and+if+so%2C+from+where%3A+Yes.+It+crawls+public+websites+with+Firefox+%28HTTP+request%2Fresponse+metadata%2C+page+metrics%2C+use+counters%3B+no+response+bodies%2C+no+user+data%29+and+reads+the+public+%60httparchive%60+BigQuery+dataset+for+the+URL+list.%0AData+Engineering+contact+for+this+project%3A+TBD%0A%0APrototype+of+a+Firefox+crawl+that+publishes+HTTP+Archive-compatible+data+to+BigQuery%3A+https%3A%2F%2Fgithub.com%2FHTTPArchive%2Fhttparchive.org%2Fissues%2F971.+Plan%3A+https%3A%2F%2Fgithub.com%2Fzcorpan%2Ffx-httparchive%2Fblob%2Fmain%2FPLAN.md.+Decision+brief%3A+https%3A%2F%2Fdocs.google.com%2Fdocument%2Fd%2F1V9ObCf5Lt0_LLMCfA1UitYSYiZ7UoxPAw_YmDaF10ws%2Fedit%3Fusp%3Dsharing%0A%0AIt+needs+a+few+GCE+VMs+%28one+controller%2C+up+to+~50+spot+n2-standard-2+crawl+agents%3B+a+top-10k+run+takes+~8-14+hours%2C+the+top-100k+run+a+few+days%29%2C+a+GCS+bucket%2C+and+a+BigQuery+dataset.+Crawls+start+with+the+top+1k+pages%2C+then+go+to+a+monthly+top-10k+crawl+with+Firefox+release%2C+plus+a+top-10k+use-counter-only+crawl+with+Firefox+Nightly+and+Chrome+Canary+about+every+2+weeks%2C+and+one+top-100k+run+to+measure+cost+at+that+size.%0A%0AIf+it+works+out%2C+scaling+to+HTTP+Archive%27s+top+1M+sites%2C+desktop+and+mobile+%28~%242.8-4.7k%2Fmonth+compute+plus+storage%2C+rough+estimate%29%2C+would+be+a+separate+request+for+an+ops-supported+project%2C+and+publishing+the+dataset+publicly+would+go+through+data+review.)

**Product/component:** Data Platform and Tools :: General

**Title:** New GCP Project Request: fx-httparchive-dev

```
GCP-compatible project name: fx-httparchive-dev
LDAP of people who require administrative privileges for this project: spieters@mozilla.com
Project timeline: 6 months, 2027-01 to 2027-06
Approximate budget for this project: up to $1500 total (I expect ~$110-220/month)
Whether this project will be used to import external data into GCP, and if so, from where: Yes. It crawls public websites with Firefox (HTTP request/response metadata, page metrics, use counters; no response bodies, no user data) and reads the public `httparchive` BigQuery dataset for the URL list.
Data Engineering contact for this project: TBD

Prototype of a Firefox crawl that publishes HTTP Archive-compatible data to BigQuery: https://github.com/HTTPArchive/httparchive.org/issues/971. Plan: https://github.com/zcorpan/fx-httparchive/blob/main/PLAN.md. Decision brief: https://docs.google.com/document/d/1V9ObCf5Lt0_LLMCfA1UitYSYiZ7UoxPAw_YmDaF10ws/edit?usp=sharing

It needs a few GCE VMs (one controller, up to ~50 spot n2-standard-2 crawl agents; a top-10k run takes ~8-14 hours, the top-100k run a few days), a GCS bucket, and a BigQuery dataset. Crawls start with the top 1k pages, then go to a monthly top-10k crawl with Firefox release, plus a top-10k use-counter-only crawl with Firefox Nightly and Chrome Canary about every 2 weeks, and one top-100k run to measure cost at that size.

If it works out, scaling to HTTP Archive's top 1M sites, desktop and mobile (~$2.8-4.7k/month compute plus storage, rough estimate), would be a separate request for an ops-supported project, and publishing the dataset publicly would go through data review.
```
