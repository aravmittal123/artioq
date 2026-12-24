# PIN code validation

Artioq separates syntax, postal existence and courier delivery eligibility.
The address workflow checks six-digit syntax, optionally checks the postal
directory, and then asks Dellivery for serviceability. It repeats the postal and
carrier checks before dispatch. If the configured directory cannot be read or
does not contain the PIN, the workflow declines the address change and returns a
localized explanation. A result from the postal directory does not grant COD
eligibility or any other carrier capability.

Set `POSTAL_DIRECTORY_CSV` to a readable, trusted Department of Posts CSV
snapshot with a `pincode` column. With no configured snapshot, postal existence
is unknown and the existing courier check still applies. Fixture tests covered
known PINs, absent PINs, missing configuration and a missing snapshot.

The official resource page was reachable. The direct CSV advertised by that page
returned HTTP 403 from the workspace, so no national snapshot was installed.
Prior sampled India Post evidence and live Dellivery serviceability observations
remain recorded in the Phase 6 evaluation report.

[Department of Posts directory catalog](https://www.data.gov.in/resource/all-india-pincode-directory-till-last-month)

## Authorized-source investigation — 24 December 2026

- The [Department of Posts resource page](https://www.data.gov.in/resource/all-india-pincode-directory-till-last-month)
  loaded successfully. It lists a publication date of 4 December 2020 and
  an update date of 10 August 2026. The [advertised CSV](https://www.data.gov.in/files/ogd20/ogdpv2dms/s3fs-public/dataurl03122020/pincode.csv)
  returned HTTP 403 with an empty body and no authentication challenge.
  This establishes access refusal from the workspace. It does not establish
  expired data, an API-key requirement for that URL, or the reason the request
  was refused.
- The [official resource API page](https://data.gov.in/apis/5c2f62fe-5afa-4119-a499-fec9d604d5bd)
  presents a resource ID but says the API is unavailable and shows a Request API
  action. The direct unauthenticated API request timed out. No bulk API response
  or authorized snapshot was obtained.
- [India Post's post-office lookup](https://www.indiapost.gov.in/locate-postoffice)
  requires CAPTCHA for queries. The [Know Your PIN Code portal](https://dac.indiapost.gov.in/mypincode/home)
  loaded and is intended for interactive, location-based lookup. The
  [official boundary catalog](https://www.data.gov.in/catalog/all-india-pincode-boundary-geo-json)
  returned “No Result Found” in the inspected response. A secondary
  [Esri boundary listing](https://www.arcgis.com/home/item.html?id=7fe4eec592004f5f992ed7492a50b18d)
  identifies itself as an ArcGIS subscriber layer. It was not used as an
  authorized bulk download.
- As a third-party spot check, [Zippopotam.us](https://api.zippopotam.us/in/110001)
  returned HTTP 200 with 19 places for 110001 and HTTP 404 for 999999.
  A missing result describes that provider's coverage. It is not an official
  determination of nonexistence. The third-party result is not wired into
  Artioq's decision path. The [GeoNames ZIP listing](https://www.geonames.org/export/zip/)
  is a separate third-party source.

No official snapshot was downloaded. There is therefore no official snapshot
download timestamp or SHA-256 to report.

## Runtime verification

The validator returns separate `YES`, `NO` or `UNKNOWN` values for format,
postal existence and courier serviceability. A missing PIN has unknown format.
An attempted malformed PIN has invalid format. When a directory is configured,
an unreadable, malformed or stale file returns postal unknown and blocks the
address update. `POSTAL_DIRECTORY_MAX_AGE_DAYS` defaults to 90 and checks local
file modification age. The operator still needs verified source publication and
download metadata when installing a real snapshot. Reloading a replaced file
invalidates the local in-memory index. Courier results are read live before
proposal and dispatch. Timeout, unavailable and malformed carrier responses
return unknown and block address updates. With no postal snapshot configured,
the application preserves courier-based validation and reports postal unknown.

An authenticated, read-only recheck of Dellivery's documented
`GET /v1/pincodes/{pincode}` returned valid but unserviceable for 110001 and
valid and serviceable for 400013. The response field `valid` is carrier data,
independent of the postal result. See [Dellivery contract evidence](api-contract.md).

| Verdict | Result |
| --- | --- |
| PIN format | PASS |
| Official directory | BLOCKED for the national snapshot. Offline runtime verification passed fixture tests. |
| Carrier serviceability | PASS for the sampled live sandbox contract and tested failure paths. |
| Competition bonus | PARTIAL for combined postal and carrier verification. Live carrier evidence is available. The national postal snapshot remains blocked. |

This postal dependency does not block unrelated Phase 7 development.

The evaluated [GeoNames India archive](https://download.geonames.org/export/zip/IN.zip)
contained 155,570 well-formed 12-column country/postal records and 19,238
distinct six-digit PIN strings. It contained 110001 and 400013 and did not
contain 999999. The download occurred on 24 December 2026, and the HTTP
Last-Modified header was 24 December 2026 at 02:53:47 UTC. Archive SHA-256
was `53792436815e5893c3706f856b9d6845dff66600492f852cd8139a0c9e57a24a`.
This is third-party coverage evidence only. It was not installed as an
authoritative postal snapshot.

Regression on isolated PostgreSQL passed **117 tests**, with zero failures
or skips. Case-level evidence is in
`artifacts/evaluation/pincode-regression.xml`.
