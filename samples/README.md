# Sample documents

Every image in this folder was drawn by `docauth.synth` and then edited by the same
helpers the evaluation harness uses, so none of it is anybody's real document. Each
page carries a footer saying it is synthetic.

| File | Built by | What a correct run returns |
| --- | --- | --- |
| `land_record_clean.jpg` | `--variants clean` | capture ok, layout matches, verdict green, action `accept` |
| `ration_card_clean.jpg` | `--variants clean` | same, on the ration card template |
| `blurry_photo.jpg` | `--variants blur` | capture fails, verdict red, action `retake` (`BLUR_HIGH`, `LOW_CONTRAST`) |
| `land_record_tampered.jpg` | `--variants tamper_name` | capture ok, tamper signal on the name field, action `review` |

Regenerate them from the repository root:

```bash
python scripts/generate_dataset.py --out /tmp/samples --types land_record --variants clean blur tamper_name
```

The verdicts above assume Tesseract is installed with the Hindi language data. Without
it the pipeline reports `OCR_ENGINE_UNAVAILABLE` and returns yellow instead of green:
that is the pipeline refusing to claim a document is good when it could not read it,
not a broken sample.
