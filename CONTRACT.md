# JSON contract v1.0

This file is the agreement between the vision pipeline (this repo, Person A) and
the Android app (Person B). The app reads the JSON that
`python -m docauth check <image>` prints. If a field is not written down here,
the app must not depend on it.

- `contract_version` is the top-level string `"1.0"`.
- Additive changes (a new field, a new reason code) keep `1.0`.
- Removing a field, renaming one, changing an enum value, or changing what a
  number means is a breaking change and bumps the version.
- Sample files: `docs/sample_result_clean.json`, `docs/sample_result_tampered.json`,
  `docs/sample_result_retake.json`.

## Invocation

```
python -m docauth check <image-path> [--pretty] [--out FILE] [--template-dir DIR]
                        [--tesseract-cmd PATH] [--lang eng+hin] [--debug-dir DIR] [--quiet]
```

One image in, one JSON object on stdout, exit code 0 whenever the image was
processed (even for a `retake` or a `red` verdict). With `--out FILE`, a copy
is also written to that file. Use `--quiet` with `--out FILE` to suppress stdout
without throwing away the verdict. Invalid command arguments exit with code 2;
an output write failure exits nonzero. An image that cannot be opened still
produces JSON: `action: "retake"`, reason `IMAGE_UNREADABLE`.

The result never includes the image. Nothing leaves the device.

## Top level

| field | type | meaning |
|---|---|---|
| `contract_version` | string | `"1.0"` |
| `generated_at` | string | ISO 8601 with offset, device clock |
| `input` | object | `path`, `sha256`, `width`, `height` of the file that was read |
| `document_type` | string \| null | one of `land_record`, `caste_certificate`, `ration_card`, `income_proof`, or `null` when the layout was not recognised |
| `document_type_label` | object \| null | `{ "en": ..., "hi": ... }` display name, or `null` |
| `action` | enum | `accept` \| `review` \| `retake` |
| `verdict` | enum \| null | `green` \| `yellow` \| `red`, or `null` only when `action` is `retake` |
| `score` | number \| null | 0.0 to 1.0, higher is more authentic; `null` only when `action` is `retake` |
| `capture` | object | the photo quality gate, see below |
| `checks` | object | `template`, `ocr`, `tamper`, `fields`, see below |
| `fields` | object | extracted values, see below |
| `verdict_components` | object | the three numbers that fed `score` |
| `reasons` | array | everything the checks want to say, see below |
| `summary` | object | `{ "en": ..., "hi": ... }` one line the app can show as-is |
| `meta` | object | `pipeline_version`, `elapsed_ms`, `offline: true`, thresholds used, template dir |

### action and verdict

`verdict` answers "does this document look authentic?". `action` answers "what
should the app do next?". They are separate so that a bad photo never has to be
labelled as a fake document.

| verdict | action | meaning |
|---|---|---|
| `green` | `accept` | every check that could run passed, no warnings |
| `yellow` | `review` | at least one warning, or the score sits between the thresholds |
| `red` | `review` | a blocking rule fired, or the score is below the yellow threshold |
| `null` | `retake` | the photo is unusable; authenticity was not judged |

When `action` is `retake`, `verdict` and `score` are `null`, and `reasons`
contains only the capture reasons. Other check details may still be present for
diagnostics, but app screens should ignore them and leave the colour unset.

### score

`score` is the weighted mean of the available components:

```
layout 0.30   (template similarity, only when a template matched)
tamper 0.45   (combined tamper checks, 1.0 = nothing found)
fields 0.25   (share of this document type's fields that were read and look valid)
```

Weights are renormalised over whichever components exist. `green` needs
`score >= 0.78` **and** no warning. `yellow` needs `score >= 0.45`. Anything
below that, or any `block` reason, is `red`. Thresholds are in `meta.thresholds`.

## capture

| field | type | meaning |
|---|---|---|
| `status` | enum | `ok` \| `retake` |
| `score` | number | 0 to 100, starts at 100 and loses points per problem |
| `metrics` | object | measured values, see below |
| `reasons` | array | capture reasons only |

`metrics`: `blur_laplacian_var`, `glare_fraction`, `skew_deg`, `skew_method`
(`hough` \| `contour` \| `none`), `perspective_deviation_deg`, `contrast_std`,
`brightness_mean`, `min_side_px`, `document_found` (bool).

`status` is `retake` when any capture reason has severity `block`: blur below
threshold, glare above threshold, skew above 8 degrees, long side under 700 px,
or a photo too dark to read.

## checks

### checks.template

| field | type | meaning |
|---|---|---|
| `status` | enum | `matched` \| `low_similarity` \| `unknown` \| `insufficient_template` |
| `document_type` | string \| null | best candidate |
| `score` | number \| null | 0 to 1 combined layout similarity |
| `candidates` | array | up to 4, each `{document_type, ssim, profile_correlation, orb_overlap, score, vertical_shift}` |
| `synthetic` | bool | true when the template came from a generated sample |
| `template_notes` | string | where the template came from |
| `vertical_shift` | number | ink-profile offset as a share of page height |
| `warp` | enum | `perspective` (page was straightened) or `resize` |

`insufficient_template` means no template is installed for anything that looks
like this page. The app should treat the layout check as not run, not as passed.

### checks.ocr

`available` (bool), `engine`, `engine_version`, `languages_used` (array),
`languages_missing` (array), `mean_conf` (0-100 or null), `word_count`, `text`
(the full read text, useful for debugging; the app should use `fields`).

If `available` is false the engine is not installed. Every other check still
ran; `fields` will be empty and `reasons` carries `OCR_ENGINE_UNAVAILABLE`.

### checks.tamper

`score` (0 to 1, 1.0 = nothing found) and `checks`, one entry per heuristic:
`ela`, `texture`, `font`, `duplicate_digits`, `seal`, `overwrite`, `dates`.
Each entry has its own `score` plus measured detail (`hotspot_ratio`,
`fields`, `seals_found`, `flagged`, and so on). Treat those detail fields as
diagnostics: they are not part of the agreement and may gain or lose keys.

### checks.fields

`score` (0 to 1 or null), `found`, `expected`.

## fields

Keyed by field name for the document type. Each entry:

| field | type | meaning |
|---|---|---|
| `value` | string \| null | the text that was read |
| `confidence` | number \| null | mean OCR confidence, 0-100 |
| `source` | enum | `region` (template box) \| `label` (found after the printed label) \| `none` |
| `label` | object | `{ "en": ..., "hi": ... }` |
| `valid` | bool | passes the field's format check (digits for IDs, parseable for dates) |
| `parsed` | string \| null | ISO date, dates only |
| `region` | array \| null | `[x0, y0, x1, y1]` on the template canvas |

Field keys per type:

- `land_record`: `owner_name`, `father_name`, `village`, `plot_no`, `area`, `record_no`, `date_of_issue`, `issuing_authority`
- `caste_certificate`: `name`, `father_name`, `caste`, `certificate_no`, `date_of_issue`, `issuing_authority`
- `ration_card`: `head_of_family`, `card_no`, `category`, `village`, `member_count`, `date_of_issue`, `issuing_authority`
- `income_proof`: `name`, `annual_income`, `certificate_no`, `date_of_issue`, `valid_until`, `issuing_authority`

## reasons

Every reason is one object:

```json
{
  "code": "BLUR_HIGH",
  "check": "quality",
  "severity": "block",
  "source": "heuristic",
  "message": { "en": "Photo is too blurry to read reliably. Hold still and retake.",
               "hi": "तस्वीर बहुत धुंधली है, पढ़ना भरोसेमंद नहीं होगा। फ़ोन स्थिर रखकर दोबारा फ़ोटो लें।" },
  "measured": 5.8,
  "threshold": 40.0
}
```

- `code` is stable and machine readable. The app switches on this.
- `severity` is `block` (forces `red`, or `retake` when it comes from `quality`),
  `warn` (caps the verdict at `yellow`), or `info` (never changes the verdict).
- `source` says where the signal came from: `heuristic` (classical image
  processing), `rule` (a plain rule over dates or numbers), or `runtime`
  (environment: OCR engine missing, template missing, template synthetic).
- `measured` and `threshold` are optional and only present when they make sense.
- `message.hi` and `message.en` are ready to show. They do not include the
  measured value; the app can append it if it wants.

Reasons are sorted: `block` first, then `warn`, then `info`.

### Reason codes

| code | check | default severity | source |
|---|---|---|---|
| `ALL_CHECKS_PASSED` | verdict | info | heuristic |
| `AUTHENTICITY_LOW_SCORE` | verdict | warn | heuristic |
| `BLUR_HIGH` | quality | block | heuristic |
| `BLUR_MODERATE` | quality | warn | heuristic |
| `DARK_IMAGE` | quality | block | heuristic |
| `DATE_UNPARSEABLE` | ocr | warn | heuristic |
| `DOCUMENT_CROPPED` | quality | warn | heuristic |
| `DOCUMENT_NOT_FOUND` | quality | warn | heuristic |
| `DOCUMENT_TYPE_UNKNOWN` | template | warn | heuristic |
| `FIELD_INVALID_FORMAT` | ocr | warn | heuristic |
| `FIELD_NOT_FOUND` | ocr | warn | heuristic |
| `GLARE_HIGH` | quality | block | heuristic |
| `GLARE_MODERATE` | quality | warn | heuristic |
| `IMAGE_UNREADABLE` | quality | block | runtime |
| `LOW_CONTRAST` | quality | warn | heuristic |
| `LOW_RESOLUTION` | quality | block | heuristic |
| `OCR_ENGINE_UNAVAILABLE` | ocr | warn | runtime |
| `OCR_LANGUAGE_HINDI_UNAVAILABLE` | ocr | warn | runtime |
| `OCR_LOW_CONFIDENCE` | ocr | warn | heuristic |
| `OCR_NO_TEXT` | ocr | warn | heuristic |
| `PERSPECTIVE_HIGH` | quality | warn | heuristic |
| `SKEW_HIGH` | quality | block | heuristic |
| `SKEW_MODERATE` | quality | warn | heuristic |
| `TAMPER_DATE_FUTURE` | tamper | warn | rule |
| `TAMPER_DATE_ORDER` | tamper | block | rule |
| `TAMPER_DUPLICATE_DIGITS` | tamper | warn | rule |
| `TAMPER_ELA_HOTSPOT` | tamper | warn | heuristic |
| `TAMPER_FIELD_OVERWRITE` | tamper | warn | heuristic |
| `TAMPER_FONT_INCONSISTENT` | tamper | warn | heuristic |
| `TAMPER_FONT_SIZE_INCONSISTENT` | tamper | warn | heuristic |
| `TAMPER_REGION_INCONSISTENT` | tamper | warn | heuristic |
| `TAMPER_SEAL_DUPLICATE` | tamper | warn | heuristic |
| `TAMPER_SEAL_MISALIGNED` | tamper | warn | heuristic |
| `TEMPLATE_IS_SYNTHETIC` | template | info | runtime |
| `TEMPLATE_LAYOUT_SHIFT` | template | warn | heuristic |
| `TEMPLATE_LOW_SIMILARITY` | template | warn | heuristic |
| `TEMPLATE_MATCHED` | template | info | heuristic |
| `TEMPLATE_MISSING` | template | warn | runtime |
