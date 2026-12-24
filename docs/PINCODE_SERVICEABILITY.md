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
