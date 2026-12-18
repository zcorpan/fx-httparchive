#!/usr/bin/env python3
"""Cost estimates for the Firefox crawl. See ESTIMATES.md for sources and caveats.

Each input is a (low, high) range; outputs are low and high totals in USD.
"""

HOURS_PER_MONTH = 730

# Compute
VMH_PER_TEST = (0.020, 0.034)  # high: HA's measured average incl. Lighthouse; low: guess without it
SPOT_PER_HOUR = (0.030, 0.030)  # n2-standard-2 spot in a cheaper US region, e.g. us-east4
SPOT_US_CENTRAL1 = 0.058256  # sensitivity: if only us-central1-priced capacity is available
IP_PER_HOUR = 0.0025  # external IPv4 on a spot VM
DISK_GIB = 20  # boot disk per VM, pd-standard
DISK_PER_GIB_HOUR = 0.000054795
CONTROLLER_PER_MONTH = (15, 50)  # small always-on VM for the queue and crawl.py

# Storage (BigQuery logical, per GiB-month) and ingestion
STORAGE_MIB_PER_TEST = (2.5 * 1024 * 1024 / 2e6, 4 * 1024 * 1024 / 2e6)  # guess: 2.5-4 TiB per 2M tests
ACTIVE_PER_GIB_MONTH = 0.000031507 * HOURS_PER_MONTH
LONG_TERM_PER_GIB_MONTH = 0.000021918 * HOURS_PER_MONTH
ACTIVE_MONTHS = 3  # long-term pricing after 90 days unmodified
WRITE_API_PER_GIB = 0.025
WRITE_API_FREE_GIB = 2 * 1024

PRE_RELEASE_TESTS = 2 * 40_000  # top 10k x 2 browsers, ~2 runs/month

# Ways to lower the cost (guesses)
PHYSICAL_ACTIVE_PER_GIB_MONTH = 0.000054795 * HOURS_PER_MONTH
PHYSICAL_LONG_TERM_PER_GIB_MONTH = 0.000027397 * HOURS_PER_MONTH
COMPRESSION = (8, 4)  # logical / physical bytes for JSON-heavy tables
VIDEO_SHARE = (0.25, 0.10)  # share of release-crawl test time spent on video and visual metrics


def vm_hour_price(i, spot=None):
    return (SPOT_PER_HOUR[i] if spot is None else spot) + IP_PER_HOUR + DISK_GIB * DISK_PER_GIB_HOUR


def compute_per_test(i):
    return VMH_PER_TEST[i] * vm_hour_price(i)


def gib_per_month(tests, i):
    return tests * STORAGE_MIB_PER_TEST[i] / 1024


def storage_bill(gib_monthly, month, retention=None, prices=None):
    """Storage bill in a given month (1-based), adding gib_monthly each month."""
    active, long_term = prices or (ACTIVE_PER_GIB_MONTH, LONG_TERM_PER_GIB_MONTH)
    total = 0
    for written in range(1, month + 1):
        age = month - written
        if retention is not None and age >= retention:
            continue
        total += gib_monthly * (active if age < ACTIVE_MONTHS else long_term)
    return total


def option(tests_per_month, i, pre_release_tests=PRE_RELEASE_TESTS, skip_video=False, physical=False):
    tests = tests_per_month + pre_release_tests
    gib = gib_per_month(tests, i)
    release_share = 1 - VIDEO_SHARE[i] if skip_video else 1
    compute = ((tests_per_month * release_share + pre_release_tests) * compute_per_test(i)
               + CONTROLLER_PER_MONTH[i])
    ingest = max(0, gib - WRITE_API_FREE_GIB) * WRITE_API_PER_GIB
    prices = (PHYSICAL_ACTIVE_PER_GIB_MONTH / COMPRESSION[i],
              PHYSICAL_LONG_TERM_PER_GIB_MONTH / COMPRESSION[i]) if physical else None
    year1_storage = sum(storage_bill(gib, m, prices=prices) for m in range(1, 13))
    later_storage = 12 * storage_bill(gib, 24, retention=12, prices=prices)
    return {
        'compute/month': compute,
        'ingestion/month': ingest,
        'storage/month after a year': storage_bill(gib, 12, prices=prices),
        'first year': 12 * (compute + ingest) + year1_storage,
        'later years, 12-month retention': 12 * (compute + ingest) + later_storage,
        'second year, no retention cap': 12 * (compute + ingest)
        + sum(storage_bill(gib, m, prices=prices) for m in range(13, 25)),
    }


def fmt(lo, hi):
    def one(x):
        if x >= 1e6:
            return f'{x / 1e6:.2f}M'
        if x >= 1e3:
            return f'{x / 1e3:.1f}k'
        return f'{x:.0f}'
    return f'${one(lo)}-{one(hi)}'


def main():
    print(f'VM-hour price: ${vm_hour_price(0):.4f} (us-central1: ${vm_hour_price(0, SPOT_US_CENTRAL1):.4f}, '
          f'{vm_hour_price(0, SPOT_US_CENTRAL1) / vm_hour_price(0):.2f}x)')
    print('Compute per test:', f'${compute_per_test(0):.5f}-{compute_per_test(1):.5f}')
    print()
    print('Per tier (compute per run, storage added):')
    for name, tests in [('Top 10k', 20_000), ('Pre-release top 10k x 2 browsers', 40_000),
                        ('Top 100k', 200_000), ('Top 10k mobile', 20_000),
                        ('Top 1M desktop', 2_000_000), ('Top 1M desktop + mobile', 4_000_000),
                        ('Full HA parity, desktop + mobile', 52_000_000)]:
        c = [tests * compute_per_test(i) for i in (0, 1)]
        g = [gib_per_month(tests, i) for i in (0, 1)]
        print(f'  {name}: {tests:,} tests, compute {fmt(*c)}, storage {g[0]:,.0f}-{g[1]:,.0f} GiB')
    print()
    months = 6  # prototype: Phases 1-2
    proto = [months * (20_000 + PRE_RELEASE_TESTS) * compute_per_test(i) + months * CONTROLLER_PER_MONTH[i]
             + 200_000 * compute_per_test(i)
             + sum(storage_bill(gib_per_month(20_000 + PRE_RELEASE_TESTS, i), m) for m in range(1, months + 1))
             for i in (0, 1)]
    print(f'Prototype, {months} months of top 10k + pre-release, plus one top-100k run: {fmt(*proto)}')
    print()
    scenarios = [
        ('Option 2: top 1M', dict(tests_per_month=4_000_000)),
        ('Option 3: full HA parity', dict(tests_per_month=52_000_000)),
        ('Option 2, physical storage billing', dict(tests_per_month=4_000_000, physical=True)),
        ('Option 2, desktop root pages only, no video, physical storage billing',
         dict(tests_per_month=1_000_000, pre_release_tests=PRE_RELEASE_TESTS // 2, skip_video=True, physical=True)),
    ]
    for name, kwargs in scenarios:
        lo, hi = option(i=0, **kwargs), option(i=1, **kwargs)
        print(name)
        for k in lo:
            print(f'  {k}: {fmt(lo[k], hi[k])}')


if __name__ == '__main__':
    main()
