# M1 pipeline (data provenance and quality) - AI_SOC layout

Python standard library only. Run everything from the repo root (the folder that holds `.git`).

## Data layout
Downloaded folders stay in `.data/` (git-ignored). `prepare_raw.py` COPIES the two needed CSV files:
```
.data/clean/sr_bh_2020/data_capec_multilabel.csv
.data/clean/httpparams/payload_full.csv
```
SecLists, CSIC 2010 and ECML/PKDD 2007 are not ingested in M1 (see roles in `config_m1.json`).

## Commands
```
python ml_service/pipeline/prepare_raw.py
python ml_service/pipeline/step1_ingest.py --config ml_service/pipeline/config_m1.json
python ml_service/pipeline/step2_audit.py  --config ml_service/pipeline/config_m1.json
python ml_service/pipeline/step3_split.py  --config ml_service/pipeline/config_m1.json
python ml_service/tests/test_pipeline_m1.py
python ml_service/pipeline/repo_check.py        # before every git add / push
```
Step 1 checks the SHA-256 of each raw file against the config and stops on a mismatch.
Exit codes: 0 ok, 1 a check FAILED, 2 integrity/schema/not-found problem, 3 unknown label values.

## Group levels (config `split.group_level`, or `--group-level` on step2/step3)
- `fine`: numbers, hex and short literals masked. Nearly one group per row on real data: weak protection.
- `mid`: coarse skeleton plus the first path segment (the "area" of the site).
- `coarse`: attack-structure template (identifiers collapse, keywords and punctuation stay). Default.
Step 2 reports the group counts of all three levels, so you can compare before choosing.
Step 3 overwrites `split.csv` each time: run the level you want to keep LAST.

## Add to .gitignore
```
ml_service/data/interim/
ml_service/data/processed/split.csv
```

## Publish only these (never `git add .`)
```
git add ml_service .gitignore
```
`ml_service/reports/` holds counts only (no request content) and may be published.
`ml_service/data/processed/split_manifest.json` holds hashes and counts and may be published.

## Notes
- The split is deterministic with no random seed; the salt in the config is recorded in the manifest.
- Mapping rules and thresholds in `config_m1.json` are a PROPOSAL for review at the M1 gate.
- `stop_criteria.json` is the proposed training stop rule for M3/M4. No training code exists yet.
- This pipeline serves the web model only. The chatbot Guard stays rules-only.
