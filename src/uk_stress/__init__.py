"""Ukrainian lexical stress marks (U+0301) for TTS text."""

from uk_stress.marks import (
    COMBINING_ACUTE,
    GIVEN_MODES,
    StressVariants,
    apply_lexicon,
    apply_stress_marks,
    builtin_defaults_path,
    builtin_lexicon_path,
    builtin_variants_path,
    has_stress_marks,
    load_defaults,
    load_lexicon,
    load_variants,
    normalize_uk_text,
    noun_genders,
    strip_stress_marks,
)

__version__ = "0.2.0"

__all__ = [
    "COMBINING_ACUTE",
    "GIVEN_MODES",
    "StressVariants",
    "__version__",
    "apply_lexicon",
    "apply_stress_marks",
    "builtin_defaults_path",
    "builtin_lexicon_path",
    "builtin_variants_path",
    "has_stress_marks",
    "load_defaults",
    "load_lexicon",
    "load_variants",
    "normalize_uk_text",
    "noun_genders",
    "strip_stress_marks",
]
