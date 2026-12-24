# maomao

Reads a photographed document on the phone and returns one JSON verdict: green, yellow or red, with reasons in Hindi and English.

## The problem

A field worker checking a land record or a caste certificate has no registry to ask and often no signal. The photo is the only evidence, and a photo is easy to edit.

## What it does

The package reads the photo on the device and prints one JSON object: a photo-quality gate, the fields it could read, a layout match against a cached template, a set of tamper signals, and a single verdict with reasons. No image leaves the device and nothing here makes a network call.

`CONTRACT.md` describes the JSON. That object is the product; the Android app that takes the photo is the other half of the build.

## What is in it

- Quality gate: blur, glare, skew, perspective, resolution, contrast, brightness. A bad photo gets a retake recommendation instead of an authenticity verdict.
- OCR through Tesseract 4 in English and Hindi, with word boxes mapped back to template fields.
- Layout match: illumination-flattened SSIM and ink-projection correlation against a template, with ORB overlap as a weak third signal.
- Tamper signals: error level analysis, paper-noise consistency, per-field character height and stroke weight, duplicated digit groups, copied or misplaced seals, date order, painted-over fields.
- A synthetic test set and an accuracy harness you can regenerate.
- Four document types, each with a template: land record, caste certificate, ration card and income proof. `python -m docauth templates` lists the ones installed.
- 35 tests.

## How it is built

Python, OpenCV, Pillow, pytesseract, and the Tesseract engine installed separately. Every check is classical image processing or a plain rule. There is no trained model.

## Run it

You need Python 3.10 or newer, and the Tesseract engine. On Windows that is the UB
Mannheim build; tick **Hindi** in its installer's language list, because a default
install ships English only and Devanagari text then comes back empty.

1. Open Command Prompt in the repository folder, the one holding `docauth`, `scripts`
   and `samples`. Every command below runs from there; from anywhere else
   `python -m docauth` cannot find the package.
2. Install the dependencies. `py -3.12` works when the Python launcher has 3.12; if
   `py -3.12 --version` says it cannot find that version, use `py -3` or `python`
   instead, in every command below.

   ```bash
   py -3.12 -m pip install -r requirements.txt
   ```

3. Check a sample photo. `samples\land_record_clean.jpg` is a generated document, so
   nothing private is involved:

   ```bash
   py -3.12 -m docauth check samples\land_record_clean.jpg --pretty
   ```

   If Tesseract is installed but not on PATH, the run reports
   `OCR_ENGINE_UNAVAILABLE`. Point at the engine once instead of editing PATH:

   ```bash
   py -3.12 -m docauth check samples\land_record_clean.jpg --tesseract-cmd "C:\Program Files\Tesseract-OCR\tesseract.exe" --pretty
   ```

4. Run the tests. `pytest` is not in `requirements.txt`; it is in `requirements-dev.txt`:

   ```bash
   py -3.12 -m pip install -r requirements-dev.txt
   py -3.12 -m pytest tests -q
   ```

### Try the retake and review paths

Run these from the same repository folder:

```bash
py -3.12 -m docauth check samples\blurry_photo.jpg --pretty
py -3.12 -m docauth check samples\land_record_tampered.jpg --pretty
```

The blurred sample should return `"action": "retake"` with no authenticity
verdict. The name-edit sample should return `"action": "review"`. See the [sample guide](samples/README.md) for all
four files and what to check if your output differs.

## Browser preview

Open [the static web demo](web/README.md) to preview the interface with a fixed
sample verdict. It does not run the Python checker or scan your own photo. Use
the CLI above when you want the verdict for a real input file.

## What it is not

- No trained model. Every score is a hand-written heuristic.
- Every template shipped is synthetic, drawn by the same generator that made the test images, so a real document will score lower and the layout numbers here are optimistic.
- Accuracy on the 44-image synthetic set, recomputed on 2026-12-20 after the template registry fix: capture gate precision and recall 1.00, tamper detection precision 0.93 and recall 0.70, action accuracy 0.86. Per tamper kind: name edit 4/4, date edit 4/4, copied seal 4/4, pasted digits 0/4, re-compressed region 0/4. Running the harness again with all four templates loading returned the same figures, so the numbers published earlier were right even while the registry was broken; `python scripts/evaluate.py` regenerates them. These are not real-world numbers.
- Tesseract is slow and literal, and weaker on Devanagari than on Latin text.
- Nothing is checked against a registry. It only says the photo is readable, the layout looks like this type, and these pixels look edited.
