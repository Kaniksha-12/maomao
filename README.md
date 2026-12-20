# maomao

Reads a photographed document on the phone and returns one JSON verdict: green, yellow or red, with reasons in Hindi and English.

## The problem

A field worker checking a land record or a caste certificate has no registry to ask and often no signal. The photo is the only evidence, and a photo is easy to edit.

## What it does

The package reads the photo on the device and prints one JSON object: a photo-quality gate, the fields it could read, a layout match against a cached template, a set of tamper signals, and a single verdict with reasons. No image leaves the device and nothing here makes a network call.

`CONTRACT.md` describes the JSON. That object is the product; the Android app that takes the photo is the other half of the build.

## What is in it

- Quality gate: blur, glare, skew, perspective, resolution, contrast, brightness. A bad photo goes back for a retake before anything else runs.
- OCR through Tesseract 4 in English and Hindi, with word boxes mapped back to template fields.
- Layout match: illumination-flattened SSIM and ink-projection correlation against a template, with ORB overlap as a weak third signal.
- Tamper signals: error level analysis, paper-noise consistency, per-field character height and stroke weight, duplicated digit groups, copied or misplaced seals, date order, painted-over fields.
- A synthetic test set and an accuracy harness you can regenerate.
- 31 tests.

## How it is built

Python, OpenCV, Pillow, pytesseract, and the Tesseract engine installed separately. Every check is classical image processing or a plain rule. There is no trained model.

## Run it

Install Python 3.10+ and the Tesseract engine (UB Mannheim build) with the Hindi language data ticked, then:

```bash
py -3.12 -m pip install -r requirements.txt
py -3.12 -m docauth check samples\land_record.jpg --pretty
py -3.12 -m pytest tests -q
```

Run everything from the repository root so `python -m docauth` finds the package.

Four ready-made documents sit in `samples/`: two clean, one blurred and one tampered. Start there instead of hunting for a photo, and read `samples/README.md` for the verdict each one should return before you try your own.

## What it is not

- No trained model. Every score is a hand-written heuristic.
- Every template shipped is synthetic, drawn by the same generator that made the test images, so a real document will score lower and the layout numbers here are optimistic.
- Accuracy on the 44-image synthetic set: capture gate precision and recall 1.00, tamper detection precision 0.93 and recall 0.70, pasted digits caught 0 of 4, re-compressed region caught 0 of 4. These are not real-world numbers.
- Tesseract is slow and literal, and weaker on Devanagari than on Latin text.
- Nothing is checked against a registry. It only says the photo is readable, the layout looks like this type, and these pixels look edited.
