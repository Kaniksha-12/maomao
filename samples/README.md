# Sample documents

Every image in this folder was drawn by `docauth.synth` and then edited by the same
helpers the evaluation harness uses, so none of it is anybody's real document. Each
page carries a footer saying it is synthetic.

| File | Built by | What a correct run returns |
| --- | --- | --- |
| `land_record_clean.jpg` | `--variants clean` | capture ok, layout matches, verdict green, action `accept` |
| `ration_card_clean.jpg` | `--variants clean` | same, on the ration card template |
| `blurry_photo.jpg` | `--variants blur` | capture fails, verdict `null`, action `retake` (`BLUR_HIGH`, `LOW_CONTRAST`) |
| `land_record_tampered.jpg` | `--variants tamper_name` | capture ok, tamper signal on the name field, action `review` |

Regenerate them from the repository root. Use a new output folder so the tracked demo images stay unchanged:

```bash
python scripts/generate_dataset.py --out regenerated-samples --types land_record --variants clean blur tamper_name
python scripts/generate_dataset.py --out regenerated-ration --types ration_card --variants clean
```

The generator keeps the original variant names. The tracked `blurry_photo.jpg`
corresponds to `regenerated-samples/land_record/land_record_blur.jpg`, and
`land_record_tampered.jpg` corresponds to
`regenerated-samples/land_record/land_record_tamper_name.jpg`. Each output folder
also has a manifest with the expected outcome for each image.

If the OCR result differs, run `tesseract --list-langs`. A missing `hin` language
pack can produce `OCR_LANGUAGE_HINDI_UNAVAILABLE` while OCR falls back to English.
`OCR_ENGINE_UNAVAILABLE` means the engine could not be found or could not run.
The capture failure determines the blurred sample's action regardless of the OCR result.
