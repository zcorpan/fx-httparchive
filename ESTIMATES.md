# Cost estimates

How the cost figures in [PLAN.md](PLAN.md) and the decision brief are calculated, what they leave out, and how the ramp narrows them. [`estimates.py`](estimates.py) does the arithmetic; change an input there and rerun it.

Prices are Google Cloud list prices as of 2026-12-18, in USD.

## Results

| | First year | Later years, 12-month retention |
| :---- | :---- | :---- |
| Option 2: top 1M, desktop + mobile, plus pre-release track | ~$42–71k | ~$47–80k |
| Option 3: full HA parity, desktop + mobile, plus pre-release track | ~$540–900k | ~$610k–1.0M |
| Prototype (Phases 1–2: ~6 months of top 10k and pre-release, one top-100k run) | ~$0.7–1.3k total | |

"First year" assumes a full year at that scale; the ramp makes the real first year cheaper. Without a retention cap, Option 2's second year is ~$54–90k, and storage keeps growing after that.

For Option 2, about 80% is compute (~$2.8–4.7k/month), ~20% storage (reaching ~$1.1–1.8k/month after a year), and ~2% ingestion.

## Inputs

| Input | Value | Source |
| :---- | :---- | :---- |
| VM-hours per test | 0.02–0.034 | High: HA's Nov 2026 crawl, 1.82M VM-hours for ~53M tests (both clients). That includes Lighthouse, response bodies and video ([`Desktop.json`](https://github.com/HTTPArchive/crawl/blob/main/Desktop.json), [`Mobile.json`](https://github.com/HTTPArchive/crawl/blob/main/Mobile.json)); this crawl skips Lighthouse and bodies. Low: a guess for that. Firefox's own time per test is unmeasured. |
| Spot `n2-standard-2` | ~$0.030/hour | A cheaper US region, e.g. us-east4 ($0.0299 on [gcloud-compute.com](https://gcloud-compute.com/n2-standard-2.html)). [Google's spot page](https://cloud.google.com/spot-vms/pricing) shows $0.058256 for us-central1. Spot prices change over time. |
| External IPv4 on a spot VM | $0.0025/hour | [VPC network pricing](https://cloud.google.com/vpc/network-pricing) |
| Boot disk | 20 GiB pd-standard, ~$0.0011/hour | [Disk pricing](https://cloud.google.com/compute/disks-image-pricing); disk size is an assumption |
| Controller VM | $15–50/month | Assumption: a small always-on VM for beanstalkd and `crawl.py` |
| Stored data per test | 1.3–2.1 MiB (2.5–4 TiB per 2M tests) | Guess. For comparison, HA's tables hold ~31 TiB/month (`pages`) and ~215–220 TiB/month (`requests`) for ~53M tests, with bodies and Lighthouse. Top pages are heavier than average. |
| BigQuery logical storage | $0.023/GiB-month active, $0.016 after 90 days unmodified | [BigQuery pricing](https://cloud.google.com/bigquery/pricing#storage-pricing) |
| BigQuery ingestion | $0.025/GiB after 2 TiB/month free | The agent writes rows with the Storage Write API (`upload_bigquery()` in `HTTPArchive/wptagent`'s `internal/process_test.py`); [pricing](https://cloud.google.com/bigquery/pricing#data-ingestion-pricing). Assumes ingested bytes ≈ stored logical bytes. |
| Pre-release track | 80k tests/month | Top 10k × 2 browsers, ~2 runs/month, costed like other tests |

All-in, a VM-hour costs ~$0.034, so a test costs ~$0.0007–0.0011 in compute.

## Cross-check against HA's costs

In Jan 2023, pmeenan [estimated](https://github.com/HTTPArchive/httparchive.org/issues/971#issuecomment-2551251901) that adding one Firefox config to HA's crawl would raise its costs by ~30%, which rviscomi [put at](https://github.com/HTTPArchive/httparchive.org/issues/971#issuecomment-2551251910) ~$20k/month. That fits this model's ~$15–26k/month of compute for full HA desktop. It implies HA's whole crawl cost ~$67k/month, or ~$0.0012–0.0013 per test over roughly 50M tests, at or just above the high end of this model's ~$0.0007–0.0011, for tests that also ran Lighthouse and stored bodies. Caveats: prices and page counts have changed since 2023, it's unclear whether "crawl expenses" include storage, and HA has since made its crawl more efficient ([#1392](https://github.com/HTTPArchive/httparchive.org/issues/1392)).

## Not included

- BigQuery queries: analysis, and the monthly staging-to-final promotion if it's done with `INSERT … SELECT` (scanning ~5–8 TiB, ~$30–50/month for Option 2) rather than free copy jobs.
- Claude tokens and engineering time.
- GCS for test artifacts (video, screenshots, traces), if kept.
- Network: VMs download pages (ingress is free), but agents outside the US would pay to write to a US dataset. The Firefox dataset must be in the US multi-region anyway to join with `httparchive`.
- Logging and monitoring.
- Extra runs, e.g. with stricter privacy settings.

## Sensitivity

- **VM-hours per test** (1.7× between low and high) is the biggest unknown.
- **Region:** in us-central1, a VM-hour costs ~$0.062, so compute is ~1.8× higher. If the cheaper regions run out of spot capacity, part of the crawl pays more.
- **Stored data per test** (1.6× between low and high) affects storage and ingestion.
- **Mobile:** HA throttles mobile CPU 8×, so mobile tests may take longer than desktop ones. The estimates use desktop's rate.

## Ways to lower the cost

Savings are for Option 2 against the figures above; most are guesses until there's real data.

- **Physical storage billing:** twice the price per GiB, but billed on compressed bytes. Guessing that JSON-heavy tables compress 4–8×, that saves ~$5–10k in the first year and ~$9–18k/year after (storage drops by ~55–80%). `bq show` reports both sizes once there's data. No functional cost.
- **Shorter retention:** the "later years" figures already assume 12 months for all tables. Against keeping everything, that saves ~$7–10k in the second year and more each year after. Keeping `pages` forever and capping only `requests` gives back part of that, depending on how the data splits between them, which is unmeasured.
- **Skip video on the release crawl:** guessing video capture and visual-metrics processing take 10–25% of test time, that saves ~$3–14k/year. It gives up Speed Index and other visual metrics, which the performance comparisons need. The pre-release track already skips it.
- **Root pages only:** on the main crawl, that halves tests and storage, saving ~$21–35k in the first year and ~$24–39k/year after. It gives up inner pages (articles, product pages, logins), where much breakage and feature use is, and matching HA's secondary pages. On the pre-release track alone it saves only ~$0.3–0.5k/year.
- **Drop mobile:** Option 2 desktop-only is ~$21–36k in the first year and ~$24–41k/year after, saving about the same as root pages only. It gives up Android-specific content and webcompat interventions, and comparisons with HA's mobile crawl, its larger client.

With all of these applied (desktop root pages only, no video, physical storage billing, 12-month retention), Option 2 is ~$7–15k/year. That gives up the visual metrics the performance comparisons need, inner pages and mobile. With only the levers that give up nothing (physical storage billing and 12-month retention), it's ~$36–63k in the first year and ~$36–66k/year after. `estimates.py` computes both.

## Narrowing the estimates during the ramp

- **Now, at no cost:** BigQuery dry runs that select only the columns the Firefox crawl will fill, for top-1M rows of HA's latest crawl, give the bytes per test without bodies and Lighthouse. That replaces the storage guess. Also check current spot prices in candidate regions.
- **Phase 1 (top 1k on one VM):** Firefox's time per test gives VM-hours per test, and the rows give bytes per test. Top-1k pages are heavier than the top-1M average, so this is an upper estimate.
- **Phase 2 (monthly top 10k in the cloud):** the billing report, with labels per track, gives the real cost per test, including preemptions, IPs, disks, the controller and ingestion, plus storage per month. After the first run, the cost per test is measured, not estimated.
- **Top-100k run (end of Phase 2):** more representative pages, at a scale that shows preemption and quota effects. Its cost per test, scaled to 1M, is the estimate for Option 2 compute. That's the go/no-go point (the checkpoint: cost per test over 1.5× the estimate), after about $1k spent.
- **Top-10k mobile run (Phase 3):** mobile's cost per test, before the 1M mobile run.
- **First 1M desktop month:** actual monthly cost; storage choices (physical billing, retention) can be settled with real table sizes.
