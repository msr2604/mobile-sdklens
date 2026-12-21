# CycloneDX SBOM

`--format cyclonedx` writes a CycloneDX 1.6 JSON SBOM, built from the [JSON output](../output-schema.md):

- `metadata.component` is the app: its id, version and the SHA-256 of each scanned file.
- Each SDK found is a `library` component. `manufacturer` is the owner company the registry
  records, with the country of its headquarters (else of incorporation), when one owner and one
  country are recorded.
- Parents, all countries, the origin status, US list entries and the detection confidence are
  `properties` named `sdklens:*`. The detection confidence is also in `evidence.identity`
  (low 0.3, medium 0.6, high 0.9).

It lists what was found, not everything in the app: SDKs that are not in the registry are not
components, and owners are the registry's sourced facts, not the vendor's own declaration.
`sdklens:coverage = incomplete` on the app means parts could not be read.
