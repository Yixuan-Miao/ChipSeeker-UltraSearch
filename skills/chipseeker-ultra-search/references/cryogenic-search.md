# Cryogenic amplifier search notes

Use only branches implied by the user's scope. Separate direct amplifier papers, embedded stages and adjacent methods. A receiver title is a lead for an embedded stage. Check the abstract before including it. Keep measurement and simulation evidence separate.

For a broad survey, search circuit names, alternate spellings, device routes, low-frequency and microwave use cases independently. Example probes include `cryogenic CMOS SiGe LNA low noise amplifier spin qubit dispersive readout MHz`, charge sensing or TIA, reflectometers and readout ICs. Search title aliases such as cryo, cryo-CMOS, cryogenic, cryogenically and noise temperature. Check relevant author clusters including Fabio Sebastiano, Edoardo Charbon and Joseph C. Bardin. Check new programs and venue aliases such as ESSERC/ESSCIRC, A-SSCC/ASSCC and TCAS-I/TCSI. Derive new terms from the actual candidates.

For a broad survey, the optional top-level `"coverage_profile": "cryogenic_amplifiers"` generates `union.coverage.json` locally. Inspect it only after an independent pass. For a narrow question use a scoped reference file and run the offline command below. The bundled sample is historical. New papers are eligible regardless of sample membership. Never use the sample as ranking input or claim general recall from it.

```text
python scripts/coverage_check.py --union UNION --catalog CATALOG --output AUDIT
```

The catalog is a list of reference objects with title, year, series and DOI when available. Optionally supply `--papers PAPERS` after selection or restrict with `--since YYYY --until YYYY --venues JSSC,ESSERC`. Check `review_queue` for retrieval and screening omissions. `possible_versions` are unverified leads based on distinctive titles and nearby years. Check authors, source and publication lineage. Do not merge or count them as formal hits. Record exclusions and unresolved papers. This check makes no API requests.
