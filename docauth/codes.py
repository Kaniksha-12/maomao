"""Stable machine-readable reason codes.

Every reason the pipeline emits carries one of these codes. The code is the
stable identifier the Android app switches on; the `message` object holds the
text to show, in Hindi and English. Adding a code is a minor change; renaming
or removing one is a breaking change and needs a CONTRACT_VERSION bump.
"""
from __future__ import annotations

from typing import Any, Dict, Optional

BLOCK = "block"
WARN = "warn"
INFO = "info"

# code: (check, default severity, english text, hindi text, source)
_TABLE: Dict[str, tuple] = {
    # ---- capture / quality -------------------------------------------------
    "IMAGE_UNREADABLE": (
        "quality", BLOCK,
        "The image file could not be opened.",
        "तस्वीर की फ़ाइल खुल नहीं सकी।",
        "runtime",
    ),
    "BLUR_HIGH": (
        "quality", BLOCK,
        "Photo is too blurry to read reliably. Hold still and retake.",
        "तस्वीर बहुत धुंधली है, पढ़ना भरोसेमंद नहीं होगा। फ़ोन स्थिर रखकर दोबारा फ़ोटो लें।",
        "heuristic",
    ),
    "BLUR_MODERATE": (
        "quality", WARN,
        "Photo is slightly blurry. Small print may be misread.",
        "तस्वीर थोड़ी धुंधली है। छोटा प्रिंट गलत पढ़ा जा सकता है।",
        "heuristic",
    ),
    "GLARE_HIGH": (
        "quality", BLOCK,
        "Strong glare is blowing out part of the page. Move away from direct light and retake.",
        "दस्तावेज़ पर तेज़ चमक से हिस्सा सफ़ेद हो गया है। सीधी रोशनी से दूर जाकर दोबारा फ़ोटो लें।",
        "heuristic",
    ),
    "GLARE_MODERATE": (
        "quality", WARN,
        "Some glare on the page. Part of the text may be hidden.",
        "दस्तावेज़ पर हल्की चमक है। टेक्स्ट का कुछ हिस्सा छिप सकता है।",
        "heuristic",
    ),
    "SKEW_HIGH": (
        "quality", BLOCK,
        "Document is tilted too far to judge. Straighten it and retake.",
        "दस्तावेज़ बहुत तिरछा है। सीधा करके दोबारा फ़ोटो लें।",
        "heuristic",
    ),
    "SKEW_MODERATE": (
        "quality", WARN,
        "Document is tilted. Results may be less reliable.",
        "दस्तावेज़ तिरछा है। नतीजे कम भरोसेमंद हो सकते हैं।",
        "heuristic",
    ),
    "PERSPECTIVE_HIGH": (
        "quality", WARN,
        "Photo is taken at an angle, so field positions are distorted.",
        "फ़ोटो तिरछे कोण से ली गई है, इससे फ़ील्ड की जगह बदल जाती है।",
        "heuristic",
    ),
    "LOW_RESOLUTION": (
        "quality", BLOCK,
        "Image resolution is too low to read the text. Move closer and retake.",
        "तस्वीर का रेज़ोल्यूशन कम है, टेक्स्ट पढ़ा नहीं जा सकता। पास जाकर दोबारा फ़ोटो लें।",
        "heuristic",
    ),
    "LOW_CONTRAST": (
        "quality", WARN,
        "Photo is washed out; text contrast is low.",
        "तस्वीर फीकी है, टेक्स्ट का कंट्रास्ट कम है।",
        "heuristic",
    ),
    "DARK_IMAGE": (
        "quality", BLOCK,
        "Photo is too dark.",
        "तस्वीर बहुत अंधेरी है।",
        "heuristic",
    ),
    "DOCUMENT_NOT_FOUND": (
        "quality", WARN,
        "Document edges were not detected. Keep the whole page inside the frame.",
        "दस्तावेज़ के किनारे नहीं मिले। पूरा पेज फ़्रेम के अंदर रखें।",
        "heuristic",
    ),
    "DOCUMENT_CROPPED": (
        "quality", WARN,
        "Part of the document is cut off at the image edge.",
        "दस्तावेज़ का कुछ हिस्सा तस्वीर के किनारे से बाहर है।",
        "heuristic",
    ),
    # ---- OCR ---------------------------------------------------------------
    "OCR_ENGINE_UNAVAILABLE": (
        "ocr", WARN,
        "Text engine is not installed, so no fields could be read.",
        "टेक्स्ट पढ़ने वाला इंजन इंस्टॉल नहीं है, इसलिए फ़ील्ड नहीं पढ़ी जा सकीं।",
        "runtime",
    ),
    "OCR_LANGUAGE_HINDI_UNAVAILABLE": (
        "ocr", WARN,
        "Hindi text model is not installed; only English text was read.",
        "हिंदी का टेक्स्ट मॉडल इंस्टॉल नहीं है; सिर्फ़ अंग्रेज़ी टेक्स्ट पढ़ा गया।",
        "runtime",
    ),
    "OCR_NO_TEXT": (
        "ocr", WARN,
        "No readable text was found in the photo.",
        "तस्वीर में कोई पढ़ने लायक टेक्स्ट नहीं मिला।",
        "heuristic",
    ),
    "OCR_LOW_CONFIDENCE": (
        "ocr", WARN,
        "Text was read with low confidence, so fields may be wrong.",
        "टेक्स्ट कम भरोसे के साथ पढ़ा गया, फ़ील्ड गलत हो सकती हैं।",
        "heuristic",
    ),
    "FIELD_NOT_FOUND": (
        "ocr", WARN,
        "Field '{field}' was not found in the text.",
        "'{field}' फ़ील्ड टेक्स्ट में नहीं मिली।",
        "heuristic",
    ),
    "FIELD_INVALID_FORMAT": (
        "ocr", WARN,
        "Field '{field}' was read but does not look like a valid value.",
        "'{field}' फ़ील्ड पढ़ी गई, पर सही फ़ॉर्मैट में नहीं लगती।",
        "heuristic",
    ),
    "DATE_UNPARSEABLE": (
        "ocr", WARN,
        "A date on the document could not be read.",
        "दस्तावेज़ की एक तारीख़ पढ़ी नहीं जा सकी।",
        "heuristic",
    ),
    # ---- template ----------------------------------------------------------
    "TEMPLATE_MATCHED": (
        "template", INFO,
        "Layout matches the saved template for this document type.",
        "लेआउट इस दस्तावेज़ टाइप के सेव किए टेम्पलेट से मेल खाता है।",
        "heuristic",
    ),
    "TEMPLATE_LOW_SIMILARITY": (
        "template", WARN,
        "Layout does not match the saved template closely.",
        "लेआउट सेव किए टेम्पलेट से ठीक से मेल नहीं खाता।",
        "heuristic",
    ),
    "TEMPLATE_MISSING": (
        "template", WARN,
        "No template is installed for this document type, so the layout check was skipped.",
        "इस दस्तावेज़ टाइप का टेम्पलेट मौजूद नहीं है, इसलिए लेआउट जाँच नहीं हुई।",
        "runtime",
    ),
    "DOCUMENT_TYPE_UNKNOWN": (
        "template", WARN,
        "Document type could not be identified from the layout.",
        "दस्तावेज़ का टाइप लेआउट से पहचाना नहीं जा सका।",
        "heuristic",
    ),
    "TEMPLATE_LAYOUT_SHIFT": (
        "template", WARN,
        "Field blocks sit in different positions than the template.",
        "फ़ील्ड ब्लॉक टेम्पलेट की तुलना में अलग जगह पर हैं।",
        "heuristic",
    ),
    "TEMPLATE_IS_SYNTHETIC": (
        "template", INFO,
        "This template was built from a generated sample, not a real document.",
        "यह टेम्पलेट जनरेट किए गए सैंपल से बना है, असली दस्तावेज़ से नहीं।",
        "runtime",
    ),
    # ---- tamper ------------------------------------------------------------
    "TAMPER_ELA_HOTSPOT": (
        "tamper", WARN,
        "One region of the page looks re-compressed differently from the rest.",
        "पेज का एक हिस्सा बाकी से अलग तरीक़े से कंप्रेस हुआ लगता है।",
        "heuristic",
    ),
    "TAMPER_REGION_INCONSISTENT": (
        "tamper", WARN,
        "Page texture is uneven in a way that edits often leave behind.",
        "पेज का टेक्सचर एक जैसा नहीं है, जैसा एडिट करने पर अक्सर दिखता है।",
        "heuristic",
    ),
    "TAMPER_FONT_INCONSISTENT": (
        "tamper", WARN,
        "Text in one field is in a different font or style from the rest of the page.",
        "एक फ़ील्ड का टेक्स्ट बाकी पेज से अलग फ़ॉन्ट या स्टाइल में है।",
        "heuristic",
    ),
    "TAMPER_FONT_SIZE_INCONSISTENT": (
        "tamper", WARN,
        "Character sizes differ inside a single field.",
        "एक ही फ़ील्ड में अक्षरों का साइज़ अलग-अलग है।",
        "heuristic",
    ),
    "TAMPER_DUPLICATE_DIGITS": (
        "tamper", WARN,
        "A number field repeats the same digit group twice, which pasted digits often cause.",
        "नंबर फ़ील्ड में अंकों का एक ही समूह दो बार है, जो चिपकाए गए अंकों से अक्सर होता है।",
        "rule",
    ),
    "TAMPER_SEAL_DUPLICATE": (
        "tamper", WARN,
        "Two seals on the page look identical, which a copied seal often causes.",
        "पेज पर दो मुहरें एक जैसी दिखती हैं, जो कॉपी की गई मुहर का संकेत हो सकता है।",
        "heuristic",
    ),
    "TAMPER_SEAL_MISALIGNED": (
        "tamper", WARN,
        "The seal is not where this document type usually carries it.",
        "मुहर अपनी सामान्य जगह पर नहीं है।",
        "heuristic",
    ),
    "TAMPER_DATE_ORDER": (
        "tamper", BLOCK,
        "Dates on the document contradict each other.",
        "दस्तावेज़ की तारीख़ें एक-दूसरे से मेल नहीं खातीं।",
        "rule",
    ),
    "TAMPER_DATE_FUTURE": (
        "tamper", WARN,
        "The document carries a date in the future.",
        "दस्तावेज़ पर भविष्य की तारीख़ है।",
        "rule",
    ),
    "TAMPER_FIELD_OVERWRITE": (
        "tamper", WARN,
        "A field looks painted over or erased.",
        "एक फ़ील्ड के ऊपर पेंट या मिटाने जैसा लगता है।",
        "heuristic",
    ),
    # ---- verdict -----------------------------------------------------------
    "AUTHENTICITY_LOW_SCORE": (
        "verdict", WARN,
        "Overall evidence gives a low authenticity score.",
        "सभी जाँचों के आधार पर भरोसे का स्कोर कम है।",
        "heuristic",
    ),
    "ALL_CHECKS_PASSED": (
        "verdict", INFO,
        "Every check that could run passed.",
        "जो जाँचें हो सकीं, वे सब पास हुईं।",
        "heuristic",
    ),
}

CODES = tuple(sorted(_TABLE))


def reason(
    code: str,
    *,
    measured: Optional[Any] = None,
    threshold: Optional[Any] = None,
    field: Optional[str] = None,
    severity: Optional[str] = None,
) -> dict:
    """Build one reason object in the shape the contract documents."""
    try:
        check, default_sev, en, hi, source = _TABLE[code]
    except KeyError:  # pragma: no cover - programming error
        raise KeyError("unknown reason code: %r" % (code,))
    if field:
        en = en.replace("{field}", field)
        hi = hi.replace("{field}", field)
    out = {
        "code": code,
        "check": check,
        "severity": severity or default_sev,
        "source": source,
        "message": {"en": en, "hi": hi},
    }
    if measured is not None:
        out["measured"] = measured
    if threshold is not None:
        out["threshold"] = threshold
    if field:
        out["field"] = field
    return out
