# Firefox crawl for HTTP Archive–compatible data (HTTPArchive/httparchive.org#971)

## Context

HTTP Archive (HA) only crawls with Chrome. HA maintainers won't run or fund a second browser's infra (pmeenan: Google provides the crawl infra; he'll review agent PRs but won't run it). Goal: a Mozilla-owned, Mozilla-paid crawler that publishes monthly Firefox data to its own BigQuery tables, schema-compatible with `httparchive.crawl.*` so it joins on `date`/`page`/`rank`. Motivation: per-page Firefox use counters (Mozilla-defined, no need to ask Chromium for counters), plus Chrome-vs-Firefox perf and webcompat comparisons. Omit response bodies (HA has them; they dominate size).

End state, as one go/no-go decision (see [Sample size](#sample-size-why-top-1m)): HA's top 1M sites monthly, desktop and then mobile, reached by a ramp (desktop 1k → 10k → 100k → 1M, then mobile 10k → 1M) with checkpoints.

Two tracks:
- **Release track (monthly):** Firefox release, HA's pages with rank ≤1M (root + secondary, ~2M tests), full data minus bodies/Lighthouse. Desktop first, then mobile emulation on the same pages.
- **Pre-release track (~every 2 weeks):** Firefox Nightly + Chrome Canary, use counters only (no video/perf), top-10k. Daily cheap check; run when both have advanced a milestone since the last run (Firefox merges and Chrome branch points are both ~2-weekly now: product-details `NEXT_MERGE_DATE`, chromiumdash `fetch_milestone_schedule`).

## Key findings

**HA pipeline today** (verified from source):
- `HTTPArchive/crawl/crawl.py`: single controller VM, beanstalkd queue (not Pub/Sub). CrUX → `gs://httparchive/urls/*.csv`; 1 secondary page per root via `crawl_links.js`; 2 retries; publishes `crawl_complete` to Pub/Sub. Test settings are in `Desktop.json` (5000/1000 kbps, 25 ms, 1920×1080, fvonly, runs:1, 300 s limit).
- Agents: GCE spot `n2-standard-2` MIGs across 7 regions, no Docker. VM image built by `HTTPArchive/wptagent-install/debian.sh` from the `HTTPArchive/wptagent` fork (branch `haprod`), which pulls `HTTPArchive/custom-metrics` hourly.
- Agent streams rows straight into BigQuery (Storage Write API, `HTTPArchive/wptagent` `internal/process_test.py` + `httparchive.py`, protobuf schemas in `schema/`). `bq_datastore`, `gcs_*` are per-job settings, so pointing at a Mozilla project needs no agent change.
- Promotion staging → `crawl` + Dataform reports: `HTTPArchive/dataform/airflow/dags/crawl_complete.py`.
- Scale/cost: Nov 2026 used 1.82M VM-hours for ~53M tests (both clients, incl. Lighthouse) ≈ 0.034 VM-h/test. `crawl.requests` is 11.2 PiB logical in total, `crawl.pages` 1.6 PiB; recent months are ~215–220 TiB/month requests and ~31 TiB/month pages, both clients, with bodies (`bq show` on the 2026-10 and 2026-11 partitions).

**Firefox in the WPT agent** (code read, not run):
- Selenium → geckodriver → Marionette plus an MV2 WebExtension; request timing is parsed from MOZ_LOG (`internal/firefox.py`, `internal/support/firefox_log_parser.py`).
- The fork's `firefox.py` was last touched in 2023. It uses `desired_capabilities`, which Selenium 4.10 removed, so it is likely broken. Upstream catchpoint has a 2024 fix.
- There's a missing comma in the MOZ_LOG module string, so DNS logging is likely off.
- Firefox path has: requests/page stats, nav timing, FCP, video-based Speed Index, custom metrics, traffic shaping.
- Firefox path lacks: bodies, Lighthouse, Wappalyzer, CPU throttle, LCP/CLS, `$WPT_REQUESTS`/`$WPT_BODIES` (`get_sorted_requests_json()` returns `'null'`, which degrades several custom metrics), and inject scripts.

**Firefox use counters** (verified in `~/git/mozilla/firefox`):
- Prefs `dom.use_counters.dump.{page,document,worker}` (`StaticPrefList.yaml:5842-5854`). Output goes through `printf_stderr` and works in release builds.
- `USE_COUNTER_PAGE: <name> - <url>` is emitted in the parent process (`dom/ipc/WindowGlobalParent.cpp:1535`) only once the page's documents are torn down. So: navigate to `about:blank` after each test, disable bfcache, and make sure the agent doesn't quit Firefox before the flush.
- Worker lines lack the worker kind and page URL.
- About 2,700 counters (`dom/base/use_counter_metrics.yaml`). The names map to the Glean names the mozilla/use-counters dashboard uses (`X`→`use.counter.page.X`, `css.X`→`use.counter.css.page.X`).
- No per-URL use counter data exists anywhere at Mozilla: telemetry has no URL.

**Mozilla infra:**
- GCP project via Data Platform "New GCP Project Request" bug (prototype projects, 6-month renewable, budget stated if >$1k, external data triggers Data SRE review).
- Public data goes to `mozilla-public-data`, with a data review per table.
- Existing scheduled-job path: `mozilla/docker-etl` + `telemetry-airflow` GKEPodOperator (single pods; good for the trigger/promotion step, not for running 10k+ browsers).
- Prior art: `mozilla/webcompat-crawls` (inactive OpenWPM MVP) and `mozilla/openwpm-crawler` (GKE + Redis, stale). OpenWPM is maintained but lags Firefox release and needs unbranded builds, so it's a poor fit. browsertime is the maintained Firefox driver (BiDi HAR, Nightly, prefs, MOZ_LOG), but its output isn't HA-shaped.

## Recommended approach

Reuse HA's own stack (`HTTPArchive/wptagent` + `crawl.py` + `httparchive.py` BQ writer + `wptagent-install`), modernizing the Firefox path and upstreaming fixes to `HTTPArchive/wptagent` (pmeenan offered review), so Firefox rows are produced by the same code and schema as Chrome rows. The same agent already does Chrome Canary use counters (`_blinkFeatureFirstUsed`, `_webdx_features`) for the pre-release track. Fallback if the Firefox path is too brittle after the spike: browsertime + a converter to HA rows.

Repo layout: this dir becomes the orchestration repo (fork of `crawl.py` with config instead of hard-coded project/bucket/beanstalk IP, URL-list builder, trigger, promotion SQL, docs). Plus a `wptagent` fork/branch for agent changes, and a `wptagent-install` variant that installs Firefox release (Mozilla APT repo) / Nightly / Chrome Canary instead of Chrome stable.

### Parity with the Chrome crawl (apples-to-apples)

Use HA's own `crawl/Desktop.json` values verbatim except for `browser` and the Chrome-only `lighthouse`/`lighthouseTrace`/`v8rcs`/`bodies`. Same machine and environment:

| Setting | HA Chrome desktop | Firefox crawl |
|---|---|---|
| Network | 5000/1000 kbps, 25 ms, agent's OS-level shaper | same values, same shaper (it's browser-independent, `desktop_browser.py`) |
| Machine | spot `n2-standard-2`, Ubuntu 22.04, same GCE regions (IP geo affects content) | same type, OS and regions |
| Window | `browser_width/height` 1920×1080 → Chrome `--window-size` | Firefox `set_window_size` sets the *outer* window, so the viewport differs by toolbar height. Measure Chrome's actual viewport from HA rows (`_actual_viewport` or similar in `payload`) and set Firefox's viewport to match exactly (`adjust_viewport` or BiDi `browsingContext.setViewport`). Record `actual_viewport` either way. |
| Other | `fvonly`, `runs:1`, `run_time_limit:300`, video on, one secondary page | same |
| Xvfb / DPR | same screen size, DPR 1 | same |
| Fonts | font packages from `wptagent-install` | same packages |
| Locale, timezone | default | match: Firefox `intl.accept_languages` = `en-US,en` (check what HA Chrome sends), same TZ |
| UA | native UA + `AppendUA` (PTST) | native Firefox UA + same `AppendUA` (deliberately different UA: sniffing differences are part of what we want to see) |
| CPU benchmark scaling | per-VM scaling | same code path |

Settings that can't match get recorded in `metadata` and documented, e.g. differences in `page_data.js` metric availability (no LCP/CLS in the Firefox path yet; add LCP via `PerformanceObserver`, which Firefox supports).

### Mobile (follow-up phase after the desktop release track works)

HA mobile is not a real device. It's desktop Chrome on the same Linux VMs with CDP emulation (`HTTPArchive/wptagent` `internal/devtools_browser.py:137-171`, `crawl/Mobile.json`):
- `setDeviceMetricsOverride` 360×512 with DPR 3 and `mobile:true`
- touch emulation, hidden scrollbars
- `setCPUThrottlingRate` 8× (scaled by the per-VM benchmark)
- 9000/9000 kbps, 170 ms
- a Moto G4 Chrome UA with the version swapped to the actual one, plus UA-CH metadata with `platform: Android`, `mobile: true` (`internal/devtools.py:1418-1481`), but no `setUserAgentOverride` `platform`, so `navigator.platform` stays the Linux VM's AFAICT
- `mobile:true` also turns on, for the duration of the emulation, `window.orientation`/`onorientationchange` (normally Android-only in Chrome, `OrientationEvent` is `{"Android": "stable"}`), overlay scrollbars, and the mobile form-control theme ([`dev_tools_emulator.cc:45-55`](https://github.com/chromium/chromium/blob/22b0f6e631dbe78e3b3133e46177a41cd2849ceb/third_party/blink/renderer/core/inspector/dev_tools_emulator.cc#L45-L55))

So the comparable Firefox setup is desktop Firefox emulating Firefox Android, roughly what DevTools RDM does:
- **Viewport + DPR:** BiDi `browsingContext.setViewport` (Firefox supports `devicePixelRatio`), and `emulation.setScreenSettingsOverride`/`setScreenOrientationOverride` (present in `remote/webdriver-bidi/modules/root/emulation.sys.mjs`).
- **Meta viewport:** `dom.meta-viewport.enabled=true`. It's off on desktop and on in GeckoView (`mobile/android/app/geckoview-prefs.js:183`); without it, mobile layouts are wrong.
- **Touch:** no BiDi touch override in Firefox, so use prefs (`dom.w3c_touch_events.enabled`, `ui.primaryPointerCapabilities`/`ui.allPointerCapabilities` for `pointer`/`hover` media queries).
- **UA:** a Firefox Android UA with the version swapped in (as HA does for Chrome) via `emulation.setUserAgentOverride` or `general.useragent.override`.
- **Android pref defaults:** copy web-facing prefs from `geckoview-prefs.js` and the 28 `@IS_ANDROID@`/`@IS_NOT_ANDROID@` defaults in `modules/libpref/init/StaticPrefList.yaml` (e.g. `dom.w3c_touch_events.legacy_apis.enabled`, `media.hls.enabled`, `webgl.default-antialias`, `dom.forms.datetime.others`). Audit which ones change web-facing behavior.
- **Webcompat interventions:** 98 of the 420 interventions in `browser/extensions/webcompat/data/interventions` are Android-only and 92 desktop-only (Dec 2026), so desktop Firefox would show breakage Android users don't get, and vice versa. Set `extensions.webcompat.platform_override=android` (`browser/extensions/webcompat/lib/intervention_helpers.js:835-848`); the few `fenix`-only ones also check the Android package name and stay off. Chrome has no equivalent site list.
- **`window.orientation`:** compiled out on desktop (`#if defined(MOZ_WIDGET_ANDROID)` in `dom/webidl/Window.webidl`), although an orientation override already fires `orientationchange` on desktop (`dom/base/ScreenOrientation.cpp:916-930`). So `"orientation" in window`, a common mobile sniff, differs from HA Chrome mobile. Fix [bug 1647559](https://bugzilla.mozilla.org/show_bug.cgi?id=1647559) (RDM; see also [bug 1231469](https://bugzilla.mozilla.org/show_bug.cgi?id=1231469)) rather than shim it: expose it when the orientation override (set by both RDM and BiDi `emulation.setScreenOrientationOverride`) or a mobile-emulation flag is active, not only `InRDMPane()`, so the crawl gets it too. It needs to be on before the global is created, which both RDM and the crawl do. A `script.addPreloadScript` shim wouldn't hit Gecko's `[UseCounter]` and differs from native, so use it only as a stopgap.
- **Other detection signals:** `general.platform.override` (an Android `navigator.platform`), `dom.maxtouchpoints.testing.value`. `navigator.hardwareConcurrency` can only be capped (`dom.maxHardwareConcurrency`), so it reports the VM's vCPUs, as in HA Chrome.
- **Scrollbars:** `ui.useOverlayScrollbars=1` to match Android and HA's hidden scrollbars.
- **Fonts:** installing Android fonts (Roboto, Noto) on the VMs narrows layout differences; it doesn't make them identical.
- **CPU throttle:** Firefox has no equivalent of CDP's renderer throttling. The closest is a cgroup CPU quota on the whole Firefox process tree (e.g. `systemd-run --scope -p CPUQuota=…`), calibrated so a benchmark page runs about 8× slower. It isn't identical, so document it and flag perf comparisons on mobile as approximate. Use-counter/webcompat comparisons aren't affected.
- **Not emulatable:** other Android-only code (~87 `.cpp` files in `dom/` and `layout/` have `MOZ_WIDGET_ANDROID` branches, mostly media, IPC, WebAuthn), GPU/WebRender backend, hardware video decoders, and real-device perf (ARM cores, thermal throttling, memory pressure, cellular networks). HA Chrome mobile has the same gap, so Firefox vs Chrome mobile stays like-for-like.
- **Ruled out:** real Firefox Android. wptagent only supports it as "blackbox" (video only, no in-page metrics or custom metrics; `internal/android_browsers.json`) and needs physical devices or nested-virt emulators, which is far costlier and unlike HA's setup.
- **Cost:** about the same as desktop, which doubles total compute (top 1M: ~$1.3–2.3k/month more). Unverified: the CPU throttle makes tests longer, so cost/test may be higher. Mobile needs no ramp of its own for scale (same infra as desktop), but cost/test and success rate (vs HA Chrome mobile, with different content from the mobile UA) are per client, so one top-10k mobile run comes before 1M.

#### Possible upstream improvements to HA's Chrome mobile emulation
Proposals for HA, not required for comparability. Each would shift HA's mobile trend lines, so it's HA's call:
- Pass an Android `platform` to `Network.setUserAgentOverride` so `navigator.platform` matches the UA and UA-CH.
- `Emulation.setHardwareConcurrencyOverride` (experimental) for a phone-like core count. Firefox can't raise it above the VM's, so this only helps comparability with a Gecko testing pref that can.
- Android fonts on the VMs (shared image work with the Firefox agent).

### Phase 0: conversations (parallel with Phase 1)
- HA monthly meeting: confirm the plan; agree on `client` naming (e.g. `firefox-desktop`) and on reading HA's URL list. Ask whether HA would link/list the dataset, and whether HA's 10k sample would accept a Firefox sample. Float the Chrome mobile emulation improvements above.
- Mozilla data team: see questions below.

- Blocker for Phase 1: a GCP sandbox project with billing. File the Data Platform "New GCP Project Request" now ([draft](drafts/gcp-project-request.md)), naming the prototype (~$0.7–1.3k for Phases 1–2; ask for up to $1.5k). The same project can host Phase 2.

Decided: modernize wptagent; end state is HA's top-1M sites (desktop, then mobile), approved as one go/no-go with the ramp below as checkpoints; public dataset from Phase 2 (start data review early); Phase 1 runs on one small x86 VM in the sandbox project.

### Phase 1: PoC on one x86 VM, top-1000
1. Spike (time-box ~2 days): make `HTTPArchive/wptagent` run one Firefox release test.
   - Port the upstream Selenium fix, fix the MOZ_LOG comma, run under Xvfb.
   - Set prefs: use-counter dump page+worker, `browser.sessionhistory.max_total_viewers=0`, disable telemetry/updates.
   - Capture stderr to its own log (separate geckodriver `log_output`, or grep `moz.log` before `on_start_processing` deletes it).
   - Verify `USE_COUNTER_PAGE` lines appear before Firefox quits.
   - Go/no-go on wptagent vs browsertime.
2. Parse use counters into the existing `features` column (`ARRAY<feature,id,type>`): `type` = `gecko-page` / `gecko-css` / `gecko-deprecated` / `gecko-worker`, `feature` = Glean-style name. That keeps queries symmetric with Chrome's `features`. Put the Firefox version in `metadata`.
3. Plumb `$WPT_REQUESTS` from the parsed request list so custom metrics work. Fetch bodies in-agent only where a custom metric needs them; store none (`bodies:0`).
4. Port Wappalyzer only if cheap. Otherwise join `technologies` from HA Chrome rows (mostly browser-independent).
5. Local controller: beanstalkd + forked `crawl.py` with a `Firefox.json` (Desktop.json settings, `browser: Firefox`, `lighthouse:0`, `bodies:0`). URL list is HA desktop root+secondary pages with rank ≤1000 for the latest month (one small clustered query on `httparchive.crawl.pages`, with a dry run first). Write to a sandbox BQ dataset.
6. Validate against HA Chrome desktop for the same pages: success rate, request counts/bytes, timing distributions, and use-counter sanity (e.g. `document.write` pages in Chrome `features` vs Firefox `documentopen...`).
7. Upstream generic Firefox fixes to `HTTPArchive/wptagent` as small PRs.

### Phase 2: cloud PoC, monthly top-10k (same architecture as top 1M)
- Mozilla GCP prototype project with:
  - Controller e2-small VM.
  - Spot `n2-standard-2` MIG (cap ~50 VMs) from a `wptagent-install`-built image.
  - Dataset `firefox_crawl_staging` → `firefox_crawl.{pages,requests}`, same partitioning/clustering as HA.
  - `sample_data` equivalent.
- Release trigger: a daily check for a new `date` partition in `httparchive.crawl.pages` (metadata only) → build URL list → crawl → promotion (partition copy + checks), via Cloud Scheduler/Workflows or docker-etl + telemetry-airflow, per data-team preference.
- Pre-release track: daily check (product-details + chromiumdash). When both Nightly and Canary milestones have advanced since the last run, crawl top-10k with each browser, `video:0`, use-counters/features only, into `prerelease.features` (`date, browser, version, page, rank, feature, type`).
- Alerting on failure rates. Cost report per run (labels per track).
- Deliverables: measured cost/run, storage/month, sample queries, and a prototype "% of crawled pages" graph for mozilla/use-counters (the chromestatus second graph).
- One top-100k run (~200k tests, ~$130–230) before scaling up, to measure cost/test and failure rates at that size.
- Checkpoint: if Firefox completes under 90% of the pages HA Chrome completed (same client), or cost/test is over 1.5× the estimate, stop or re-scope with the decision maker. A test completes if it writes a page row; HA's crawl writes tests that still fail after retries to `httparchive.crawl_failures`, so every page in `httparchive.crawl.pages` is one Chrome completed.

### Phase 3: top 1M desktop, then mobile
- Move to an ops-supported project. Raise quotas/MIG caps across regions for ~2M tests/month per client.
- URL list = HA pages with rank ≤1M (root + secondary). Rough compute estimate: ~0.02–0.034 VM-h/test × ~$0.034/VM-h (spot ~$0.03 in a cheaper US region, plus external IP and boot disk) ≈ $1.3–2.3k/month per client. See [ESTIMATES.md](ESTIMATES.md).
- Storage without bodies: guess ~2.5–4 TiB/month logical per client, accumulating, so retention/physical-billing choices matter (keep `pages` forever, `requests` e.g. 12 months).
- Mobile (see above) on the same pages once desktop runs unattended: first one top-10k mobile run (~20k tests) with the same checkpoint against HA Chrome mobile, then top 1M. Land the [bug 1647559](https://bugzilla.mozilla.org/show_bug.cgi?id=1647559) fix in release before the top-10k mobile run, or use the shim until then.
- Public dataset + data review; docs on httparchive.org-style reference pages.

### Rough cost per tier (to validate in Phase 2; derivation in [ESTIMATES.md](ESTIMATES.md))
| Tier | Tests/run | Compute/run | Storage |
|---|---|---|---|
| Local top-1k | ~2k | $0 | <1 GiB |
| Cloud top-10k release | ~20k | ~$13–23 | ~25–40 GiB/month |
| Pre-release top-10k ×2 browsers | ~40k, no video | ~$27–46, ~2×/month | ~50–80 GiB |
| Top-100k, one run | ~200k | ~$130–230 | ~0.25–0.4 TiB |
| Top-10k mobile, one run | ~20k | ~$13–23 at desktop's rate (more if throttling slows tests) | ~25–40 GiB |
| **Top-1M desktop, monthly** | ~2M | ~$1.3–2.3k | ~2.5–4 TiB/month added |
| **Top-1M desktop + mobile, monthly** | ~4M | ~$2.7–4.6k | ~5–8 TiB/month added |
| Full HA desktop (not planned) | ~22M | ~$15–26k | ~28–45 TiB/month added |
| Full HA desktop + mobile (not planned) | ~52M | ~$35–59k | ~65–105 TiB/month added |

### Sample size: why top 1M

Compat questions are mostly about rare features, so the page count decides what the data can answer (rules from the `httparchive` skill):
- With 0 hits in n pages, the 95% upper bound is ~3.7/n: 0.037% at 10k, 0.0037% at 100k, 0.00037% at 1M. Blink's typical deprecation threshold is 0.001% of page loads (see [XSLT intent](https://groups.google.com/a/chromium.org/g/blink-dev/c/CxL4gYZeSJA/m/yNs4EsD5AQAJ)), so only ≥1M can show usage is below it.
- 10k is only enough for common features. A feature at ~10 per million gives ~10 pages at 1M (95% CI ~5–18): enough to find and inspect cases, but coarse.
- Beyond 1M depends on rarity: breakage at 1–10 per million (XSLT broken pages ≈ 2.5 per million) gives a handful of pages at 1M; the full crawl gives ~11–15× more (~11M desktop and ~15M mobile sites in the 2026-12 crawl), enough to group by cause and contact owners.

Past research, desktop pages by rank bucket (top 1M ≈ 9% of ~11.65M desktop root pages):

| Case | Whole crawl | ≤1M | ≤100k | ≤10k |
|---|---|---|---|---|
| XSLT PI applied (`zcorpan/xslt-compat-11523` `hits.csv`, 2026-09, all pages) | 208 | 9 | 0 | 0 |
| `XSLTProcessor` constructed (same) | 1,217 | 96 | 8 | 2 |
| `document` shadowing, Blink counter 4872 (`zcorpan/document-shadowing-compat-10687` `queries/4872-pages.csv`, 2026-10, root) | 269 | 24 | 1 | 0 |
| `mozGetAll` called on load (`zcorpan/mozgetall-compat-1577227` `runs/detect/on.jsonl`, 2026-10) | 6 pages / 3 sites | 2 / 1 | 2 / 1 | 0 |

Top-1M rates were similar to the whole crawl's, lower for tail-heavy features (XSLT PI). For features Chrome also counts, HA's full Chrome crawl gives the tail ratio; label Firefox-only rates as top-1M rates. `mozGetAll` is Firefox-only: finding its 6 pages took a 71.6 TiB body scan (~$448) plus loading 948 candidates in Firefox, versus one use-counter query with this crawl: ~$0.20 at top 1M, ~$2 at full parity (a dry run of a use-counter query on HA's Chrome desktop crawl scans 0.37 TiB, $2.34; the top 1M is ~8% of its tests). A random tail sample (e.g. 200k pages from ranks >1M) was considered and dropped: a ~20/M feature gives ~3–5 hits there, too few to estimate the tail rate or find new cases.

## Questions for the Mozilla data team
- Which GCP project/org should host this (prototype → ops-supported), and who's the Data Engineering contact?
- Is GCE spot MIGs acceptable, or must it be GKE? Is there a preferred scheduler (telemetry-airflow vs Cloud Scheduler/Workflows)?
- Can the dataset be public: `mozilla-public-data` vs a public dataset in our own project? What does data review need for crawled third-party web data (URLs, headers, cookies-in-headers)?
- Storage billing model (physical vs logical), retention policy, budget alerts, and who pays for public query costs (readers pay their own; confirm).
- Reading `httparchive` public BQ from Mozilla's project (cross-org egress/query billing).

## Out of scope / later
Lighthouse, response bodies, Safari, real Firefox Android devices (gaps under Mobile, "Not emulatable"). Full HA parity (all ~11M desktop and ~15M mobile sites) would be a separate decision.

## Verification
- Phase 1: a single-URL Firefox test produces a HAR/page row with non-empty `features` of `gecko-*` types, matching a manual `dom.use_counters.dump.page` run of the same URL in Firefox release. Then a top-1000 run where Firefox completes ≥90% of the pages HA Chrome completed, and a sample join query against `httparchive.crawl.pages` (dry-run first).
- Phase 2: two consecutive unattended monthly runs and one pre-release run land in BQ with alerts silent and cost within estimate; the top-100k run passes the checkpoint.
- Phase 3: the first top-1M desktop run, the top-10k mobile run, and the first top-1M mobile run each complete ≥90% of the pages HA Chrome completed (same client), with cost within 1.5× the estimate.
