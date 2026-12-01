"""Ukrainian lexical stress marks (U+0301) for TTS text."""

from uk_stress.marks import (
    COMBINING_ACUTE,
    GIVEN_MODES,
    apply_lexicon,
    apply_stress_marks,
    builtin_lexicon_path,
    has_stress_marks,
    load_lexicon,
    normalize_uk_text,
    strip_stress_marks,
)

__version__ = "0.1.0"

__all__ = [
    "COMBINING_ACUTE",
    "GIVEN_MODES",
    "__version__",
    "apply_lexicon",
    "apply_stress_marks",
    "builtin_lexicon_path",
    "has_stress_marks",
    "load_lexicon",
    "normalize_uk_text",
    "strip_stress_marks",
]
