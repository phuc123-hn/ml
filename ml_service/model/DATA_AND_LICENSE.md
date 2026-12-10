# Data sources, license status and how to rebuild the weights

**Tóm tắt (VI):** File `artifacts/b3_dev.bin` chỉ chứa trọng số mô hình (các con số), không chứa dòng dữ liệu nào.
Mô hình được huấn luyện trên tập TRAIN của hai bộ dữ liệu công khai (HttpParams, SR-BH 2020). Repo này **không**
phân phối lại dữ liệu gốc. Giấy phép của từng bộ ghi bên dưới (HttpParams: MIT, SR-BH 2020: CC0 theo một trang trung gian, cần xác nhận thêm).
Muốn tái tạo, bấm đúp `ml_setup.bat` để tự tải dữ liệu từ nguồn gốc, hoặc làm tay theo hướng dẫn ở cuối file.

## What is published here

| File | What it is |
|---|---|
| `ml_service/model/artifacts/b3_dev.bin` | Numeric weights only (IDF, coefficients, intercepts as float64). About 8 MB. |
| `ml_service/model/artifacts/b3_dev.json` | Model card: format, classes, feature count, SHA-256 of the `.bin`, status. |

- Model id `b3-dev-cleantrain`, format `b3-linear-v1`: hashed character n-grams (2 to 5), TF-IDF, logistic regression.
- Classes: `normal`, `sqli`, `xss`. Nothing else.
- Status: **DEV ONLY, advisory, not measured. The test split was not used.** Scores are not calibrated probabilities.
- The file holds no request text and no labels. It was not designed to reproduce training rows, but we make no formal
  guarantee about that.
- `b3_infer.py` refuses to load the weights if their SHA-256 does not match the model card.

## Training data and license status

No dataset rows are in this repository. `.data/` and the processed split files are git-ignored. The weights were trained
on the TRAIN split of the M1 pipeline output built from the two sources below.

| Source | Where it comes from | License status |
|---|---|---|
| SR-BH 2020 multi-label dataset | Sureda Riera, Bermejo Higuera, Bermejo Higuera, Sicilia Montalvo, Martinez Herraiz. Harvard Dataverse, 2022, v1.2. Paper: Computers & Security 120 (2022) 102788, doi 10.1016/j.cose.2022.102788 | A university listing shows **CC0 1.0** for the dataset. The paper itself is CC BY 4.0. **Confirm on the Dataverse page before relying on it.** |
| HttpParams dataset | GitHub `Morzeux/HttpParamsDataset`, file `payload_full.csv` ("several benign and attack samples usable as values in the HTTP protocol") | **MIT**, as shown by the `LICENSE` file in that repository. Its README says the data was built from CSIC 2010 benign payloads and from attack samples produced with sqlmap, XSSYA, Vega Scanner and FuzzDB. We did not review the terms of those upstream sources. |

Notes:
- The M1 report (`ml_service/reports/modules/M1_report.md`) records the license and provenance item (AC-07) as **PARTLY** done.
  This file does not close it.
- MIT asks that the copyright and license notice stay with copies of the data. We do not copy the data here, only
  credit it. Whether trained weights count as a derivative work is a legal question we have not settled, and this is
  not legal advice. The upstream sources of HttpParams (CSIC 2010 and the attack tools) have their own terms.
- If either owner objects, open an issue and the weights will be removed from the repository.
- This repository has no `LICENSE` file for the code yet. Until one is added, reuse of the code is not granted either.

## Known limits (read before using the weights)

- Only 3 classes. Path traversal, command injection and others can be rated `normal`.
- `xss` has only 532 rows from one source. In our own fake checks, event-handler XSS (`<svg onload=`, `<body onload=`,
  `<details ontoggle=`, `<input onfocus=`) was weak or missed, and HTML-entity obfuscation (`&#x61;`) lowered the score further.
  `ml_service/model/guard_xss_hints.py` covers these cases with rules, as a hint only.
- The checks above are hand-picked fake requests. They are exploration, not a measurement.
- Never use the score to block traffic by itself.

## Rebuild the weights yourself (instead of trusting the file)

1. Easiest on Windows: double-click `ml_setup.bat`. It creates `.venv-ml`, installs the requirements and downloads
   the two datasets into `.data/` (git-ignored) after asking you. Double-click `ml_run.bat` to open the local test UI.
   By hand: download both datasets from the sources above and read their licenses.
2. The files must be where the pipeline expects them (see `ml_service/pipeline/README.md`). The M1 run used
   `.data/HttpParams/payload_full.csv` and `.data/SR-BH 2020/data_capec_multilabel.csv`.
3. Rebuild the records and split, then the model: `run_model.ps1 -RunPipeline` runs the tests and the dev harness,
   and `python ml_service/model/export_model.py` writes a new `b3_dev.bin` and `b3_dev.json`
   (see `ml_service/model/README.md`).
4. Compare the new `b3_dev.json` with the published one. A different SHA-256 is expected if the data or library
   versions differ.
