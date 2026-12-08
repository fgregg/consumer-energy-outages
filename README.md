# consumer-energy-outages

**Archived. This scraper has moved to [fgregg/michigan-outages](https://github.com/fgregg/michigan-outages).**

This repository holds hourly snapshots of the Consumers Energy outage map from July 2023 to
December 8, 2026, collected by GitHub Actions. Every one of them, byte for byte, is
now part of the Michigan outage archive, which scrapes both DTE and Consumers Energy
hourly on Cloudflare:

* Raw snapshots, one tarball per month: `https://data.bunkum.us/raw/consumers/ce-YYYY-MM.tar.gz`
* A clean database of outages and how each one changed, with an API: <https://outages.bunkum.us/>
