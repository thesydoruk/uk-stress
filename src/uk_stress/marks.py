"""Ukrainian lexical stress marking for TTS text.

Ukrainian stress is lexical: it cannot be derived from spelling, so a TTS model
has to memorise it per word form. Models and phonemizers that read U+0301
(combining acute) after the stressed vowel can be steered with explicit marks,
including on words they never learned.

The marks come from ukrainian-word-stress (dictionary, optionally Stanza for
heteronyms), corrected by a lexicon of overrides and a few context rules for
homonyms the dictionary cannot separate.

When the marked text trains a model, training text and synthesis input must be
marked by the same version with the same settings.
"""

from __future__ import annotations

import logging
import re
from functools import lru_cache
from importlib import resources
from pathlib import Path

COMBINING_ACUTE = "\u0301"
STANZA_INSTALL_HINT = "pip install 'uk-stress[stanza]'"
_LOGGER = logging.getLogger(__name__)


def _preserve_case(template: str, replacement: str) -> str:
    """Copy capitalisation from ``template`` onto ``replacement`` (keeps ')."""
    if template.isupper():
        return "".join(ch.upper() if ch.isalpha() else ch for ch in replacement)
    if template[:1].isupper():
        chars: list[str] = []
        uppercased = False
        for ch in replacement:
            if ch.isalpha() and not uppercased:
                chars.append(ch.upper())
                uppercased = True
            else:
                chars.append(ch)
        return "".join(chars)
    return replacement


# ASR / book OCR often drops the Ukrainian apostrophe before jotated vowels.
# Pattern group(1) is the head used for capitalisation; replacement is the
# corrected head (apostrophe included). Order: longer / more specific first.
_APOSTROPHE_FIXES: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pat, re.IGNORECASE), repl)
    for pat, repl in (
        (r"\b(пам)(?=[яюєї])", "пам'"),
        (r"\b(зв)я(?=[зж])", "зв'я"),
        (r"\b(ім)(?=я)", "ім'"),
        (r"\b(кров)(?=ю)", "кров'"),
        (r"\b(м)яс", "м'яс"),
        (r"\b(в)я(?=[зжснлтд])", "в'я"),
        (r"\b(п)ят", "п'ят"),
        (r"\b(об)є", "об'є"),
        (r"\b(під)ї", "під'ї"),
        (r"\b(роз)ї", "роз'ї"),
        (r"\b(з)ї", "з'ї"),
        (r"\b(з)яв", "з'яв"),
        (r"\b(з)єд", "з'єд"),
        (r"\b(б)є", "б'є"),
        (r"\b(в)ю", "в'ю"),
    )
)

_APOSTROPHE_CHARS = {
    "\u2019",  # ’
    "\u2018",  # ‘
    "\u02bc",  # ʼ
    "\uff07",  # ＇
    "`",
}

_WORD_RE = re.compile(
    r"[A-Za-zА-Яа-яЁёІіЇїЄєҐґ'’ʼ\u0301-]+",
    re.UNICODE,
)

_cpu_stanza_patched = False
_homonym_patch_installed = False

# When the dictionary lists two accents and skip would leave the word bare,
# pick the reading that matches Stanza features. No match → still skip, so a
# rare alternate is not forced the way a lexicon override would force it.
# Values are insert-after indexes used by ukrainian_word_stress.
#
# зв'язок (masc, connections / dating) vs зв'язка (fem, bundle): the
# dictionary puts both stem and ending stress on the same masc tags.
_ZVIAZOK_VS_ZVIAZKA: tuple[tuple[tuple[str, ...], int], ...] = (
    (("Gender=Masc",), 7),  # зв'язку́ / зв'язки́ / зв'язка́ми
    (("Gender=Fem",), 4),  # зв'я́зку / зв'я́зки / зв'я́зками
)

_HOMONYM_ACCENT_BY_FEATS: dict[str, tuple[tuple[tuple[str, ...], int], ...]] = {
    "зв'язок": ((("Gender=Masc",), 6),),  # зв'язо́к
    "зв'язку": _ZVIAZOK_VS_ZVIAZKA,
    "зв'язком": ((("Gender=Masc",), 7),),  # зв'язко́м
    "зв'язки": _ZVIAZOK_VS_ZVIAZKA,
    "зв'язків": _ZVIAZOK_VS_ZVIAZKA,
    "зв'язкам": _ZVIAZOK_VS_ZVIAZKA,
    "зв'язками": _ZVIAZOK_VS_ZVIAZKA,
    "зв'язках": _ZVIAZOK_VS_ZVIAZKA,
    # Only when the required tag actually separates the two dictionary readings.
    "бути": ((("VerbForm=Inf",), 2),),  # бу́ти, not emphatic бути́
    "піти": ((("VerbForm=Inf",), 4),),  # піти́
    "тікати": ((("VerbForm=Inf",), 4),),  # тіка́ти
    # наси́пати (pf) / насипа́ти (ipf) share the same Inf tags. Stanza also
    # tags почали насипати as Perf, so Aspect cannot separate them.
    "насипати": ((("VerbForm=Inf",), 6),),  # насипа́ти
    "поводилися": ((("Number=Plur",), 4),),  # пово́дилися (behave)
    "поводились": ((("Number=Plur",), 4),),
    # стрільби́ (gen of стрільба́) vs стрі́льби (pl. shooting drills).
    "стрільби": (
        (("Case=Gen", "Number=Sing"), 8),
        (("Number=Plur",), 4),
    ),
    "помилки": (
        (("Number=Plur",), 7),  # помилки́
        (("Case=Gen", "Number=Sing"), 4),  # поми́лки
    ),
    "вислухати": ((("VerbForm=Inf",), 2),),  # ви́слухати
    "вислухали": ((("Number=Plur",), 2),),  # ви́слухали
    "вислухав": ((("Number=Sing",), 2),),
    "вислухала": ((("Number=Sing",), 2),),
    "вислухай": ((("Mood=Imp",), 2),),
    "вислухайте": ((("Mood=Imp",), 2),),
    "послухати": ((("VerbForm=Inf",), 5),),  # послу́хати
    "послухай": ((("Mood=Imp",), 5),),  # послу́хай
    "послухайте": ((("Mood=Imp",), 5),),  # послу́хайте
    "своїм": ((("Case=Ins",), 4),),  # свої́м, not dative сво́їм
    "руці": ((("Case=Dat",), 4), (("Case=Loc",), 4)),  # руці́
    "спокої": ((("Case=Loc",), 3),),  # спо́кої
    "сорок": ((("upos=NUM",), 2),),  # со́рок
    "саме": (
        (("upos=ADV",), 2),  # са́ме «що саме»
        (("upos=PART",), 2),
    ),
    "батьків": (
        (("upos=NOUN",), 6),  # батькі́в
        (("upos=ADJ",), 2),  # ба́тьків
    ),
    "коли": (
        (("upos=ADV",), 4),  # коли́ «when»
        (("upos=CCONJ",), 4),
        (("upos=SCONJ",), 4),
        (("upos=NOUN",), 2),  # ко́ли, gen of ко́ла the drink
    ),
    "яка": (
        (("upos=PRON",), 3),  # яка́
        (("upos=DET",), 3),
        (("upos=NOUN",), 1),  # я́ка, gen/acc of як the animal
    ),
    "яку": (
        (("upos=PRON",), 3),  # яку́
        (("upos=DET",), 3),
        (("upos=NOUN",), 1),  # я́ку, dat/loc of як
    ),
    "зірки": (
        (("Number=Plur",), 5),  # зірки́
        (("Case=Gen", "Number=Sing"), 2),  # зі́рки
    ),
    # птахи́ (pl. of птах) vs пта́хи (gen of пта́ха).
    "птахи": (
        (("Number=Plur",), 5),
        (("Case=Gen", "Number=Sing"), 3),
    ),
    "птахам": ((("Number=Plur",), 5),),  # птаха́м
    "птахами": ((("Number=Plur",), 5),),
    "птахах": ((("Number=Plur",), 5),),
}


def has_stress_marks(text: str) -> bool:
    return COMBINING_ACUTE in text


def strip_stress_marks(text: str) -> str:
    return text.replace(COMBINING_ACUTE, "")


def normalize_uk_text(text: str) -> str:
    """Repair apostrophes and quote variants so dictionary lookup can match."""
    if not text:
        return text
    for ch in _APOSTROPHE_CHARS:
        text = text.replace(ch, "'")
    # Spacing acute after a letter is a mistaken stress mark; elsewhere, apostrophe.
    text = re.sub(r"(?<=[А-Яа-яІіЇїЄєҐґA-Za-z])\u00b4", COMBINING_ACUTE, text)
    text = text.replace("\u00b4", "'")
    for pattern, repl in _APOSTROPHE_FIXES:

        def _sub(match: re.Match[str], *, _repl: str = repl) -> str:
            return _preserve_case(match.group(1), _repl)

        text = pattern.sub(_sub, text)
    return text


def _casefold_key(word: str) -> str:
    return strip_stress_marks(word).replace("\u2019", "'").casefold()


def _match_case(template: str, stressed: str) -> str:
    """Copy capitalisation from ``template`` onto a stressed lexicon form."""
    plain_template = strip_stress_marks(template)
    plain_stressed = strip_stress_marks(stressed)
    if plain_template.isupper():
        out: list[str] = []
        for ch in stressed:
            out.append(ch.upper() if ch != COMBINING_ACUTE else ch)
        return "".join(out)
    if plain_template[:1].isupper() and plain_template[1:].islower():
        chars = list(stressed)
        for i, ch in enumerate(chars):
            if ch != COMBINING_ACUTE:
                chars[i] = ch.upper()
                break
        return "".join(chars)
    if plain_template == plain_stressed:
        return stressed
    # Fallback: keep lexicon spelling.
    return stressed


def builtin_lexicon_path() -> Path:
    """The lexicon shipped with the package (unambiguous general overrides)."""
    return Path(str(resources.files(__package__).joinpath("lexicon.txt")))


def load_lexicon(*paths: str | Path, builtin: bool = True) -> dict[str, str]:
    """Map casefolded unstressed form → stressed form, ready for ``lexicon=``.

    The built-in lexicon comes first unless ``builtin`` is False; each file in
    ``paths`` is laid over the previous ones, so a project file wins on a word
    both list. A missing file contributes nothing.
    """
    sources = [builtin_lexicon_path(), *paths] if builtin else list(paths)
    merged: dict[str, str] = {}
    for path in sources:
        merged.update(_load_lexicon_file(str(Path(path).resolve())))
    return merged


@lru_cache(maxsize=16)
def _load_lexicon_file(path: str) -> dict[str, str]:
    file_path = Path(path)
    if not file_path.is_file():
        return {}

    lexicon: dict[str, str] = {}
    for line_no, raw in enumerate(file_path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "\t" in line:
            source, target = line.split("\t", 1)
            source, target = source.strip(), target.strip()
        else:
            source, target = strip_stress_marks(line), line
        if not source or not target:
            _LOGGER.warning("stress lexicon %s:%d: empty entry, skipped", file_path, line_no)
            continue
        if COMBINING_ACUTE not in target:
            _LOGGER.warning(
                "stress lexicon %s:%d: target has no U+0301, skipped: %s",
                file_path,
                line_no,
                target,
            )
            continue
        lexicon[_casefold_key(source)] = target
    return lexicon


def _lexicon_form(word: str, lexicon: dict[str, str]) -> str | None:
    hit = lexicon.get(_casefold_key(word))
    if hit is None:
        return None
    return _match_case(word, hit)


def apply_lexicon(text: str, lexicon: dict[str, str]) -> str:
    """Replace whole words using the stress lexicon (lexicon wins).

    Hyphenated compounds also try each stem, so ``коли́-небудь`` becomes
    ``коли́-не́будь`` from the ``не́будь`` entry without listing every form.
    """
    if not text or not lexicon:
        return text

    def repl(match: re.Match[str]) -> str:
        word = match.group(0)
        hit = _lexicon_form(word, lexicon)
        if hit is not None:
            return hit
        if "-" not in strip_stress_marks(word):
            return word
        parts = word.split("-")
        rewritten = [_lexicon_form(part, lexicon) or part for part in parts]
        if rewritten == parts:
            return word
        return "-".join(rewritten)

    return _WORD_RE.sub(repl, text)


def _install_cpu_stanza_pipeline() -> None:
    """Force Stanza onto CPU so stress marking does not contend for the TTS GPU."""
    global _cpu_stanza_patched
    if _cpu_stanza_patched:
        return

    import ukrainian_word_stress.stressify_ as stressify_mod

    def _create_stanza_pipeline():
        try:
            import stanza
        except ImportError as exc:  # pragma: no cover - import guard mirrored from upstream
            raise RuntimeError(
                f"Stanza is required for disambiguation='stanza'. Install it with: {STANZA_INSTALL_HINT}"
            ) from exc

        try:
            return stanza.Pipeline(
                "uk",
                processors="tokenize,pos,mwt",
                download_method=stanza.pipeline.core.DownloadMethod.REUSE_RESOURCES,
                logging_level=logging.getLevelName(_LOGGER.getEffectiveLevel()),
                device="cpu",
            )
        except Exception as exc:  # pragma: no cover - upstream init errors
            raise RuntimeError(
                "Failed to initialize the Stanza Ukrainian pipeline on CPU. "
                "Download models with: python -c \"import stanza; stanza.download('uk')\""
            ) from exc

    stressify_mod._create_stanza_pipeline = _create_stanza_pipeline  # type: ignore[attr-defined]
    _cpu_stanza_patched = True


def _preferred_homonym_accent(parse: dict) -> int | None:
    """Accent index when Stanza tags pick one reading, or None to keep skip."""
    word = _casefold_key(str(parse.get("text") or ""))
    rules = _HOMONYM_ACCENT_BY_FEATS.get(word)
    if not rules:
        return None
    feats = str(parse.get("feats") or "")
    feat_list = [part for part in feats.split("|") if part]
    feat_list.append(f"upos={parse.get('upos') or ''}")
    for required, accent in rules:
        if all(tag in feat_list for tag in required):
            return accent
    return None


def _install_homonym_disambiguation() -> None:
    """Prefer the Stanza-tagged reading even if skip or a unique dict match
    already picked the other accent (e.g. genderless past-plural rows).

    ``on_ambiguity=all`` is not enough: once Stanza tags uniquely match one
    dictionary row, the library returns that row and never collects the
    other accents. Read the raw trie record instead.
    """
    global _homonym_patch_installed
    if _homonym_patch_installed:
        return

    import ukrainian_word_stress.stressify_ as stressify_mod

    original = stressify_mod._accent_positions_from_values
    skip = getattr(stressify_mod.OnAmbiguity, "Skip", "skip")

    def _accent_positions_from_values(values, parse, on_ambiguity=skip):
        preferred = _preferred_homonym_accent(parse)
        text = str(parse.get("text") or "")
        # Title-case trie rows (Коли) may omit the lowercase homonym's
        # other accent, so do not require preferred to appear in ``values``.
        if preferred is not None and 0 < preferred <= len(text):
            return [preferred]
        return original(values, parse, on_ambiguity)

    stressify_mod._accent_positions_from_values = _accent_positions_from_values
    _homonym_patch_installed = True


@lru_cache(maxsize=8)
def _stressifier(on_ambiguity: str, disambiguation: str, prefer_cpu: bool):
    try:
        from ukrainian_word_stress import StressSymbol, Stressifier
    except ImportError as exc:  # pragma: no cover - depends on the install extras
        raise ImportError(
            "ukrainian-word-stress is required for stress marking. "
            "Install it with: pip install uk-stress"
        ) from exc

    if disambiguation == "stanza" and prefer_cpu:
        _install_cpu_stanza_pipeline()
    _install_homonym_disambiguation()

    return Stressifier(
        stress_symbol=StressSymbol.CombiningAcuteAccent,
        on_ambiguity=on_ambiguity,
        disambiguation=disambiguation,
    )


# Stanza often tags the rare reading as the common function-word POS.
_DRINK_BEFORE_KOLI = frozenset(
    {
        "кола",
        "колу",
        "колі",
        "колою",
        "нука",
        "пляшка",
        "пляшки",
        "пляшку",
        "пляшці",
        "пляшкою",
        "пляшок",
        "склянка",
        "склянки",
        "склянку",
        "склянці",
        "склянкою",
        "напій",
        "напою",
        "напої",
        "випий",
        "випити",
        "банка",
        "банки",
        "банку",
    }
)
_YAK_ANIMAL_PREV = frozenset(
    {
        "ріг",
        "роги",
        "рогів",
        "рогами",
        "шерсть",
        "шкура",
        "шкуру",
        "шкури",
        "хутро",
        "стадо",
        "стада",
        "сіно",
        "сіна",
        "як",
        "яків",
    }
)
_BATKIV_ADJ_NEXT = frozenset(
    {
        "дім",
        "дома",
        "будинок",
        "будинку",
        "голос",
        "голосу",
        "наказ",
        "наказу",
        "кімната",
        "кімнаті",
        "речі",
        "речей",
        "спадок",
        "спадку",
        "брат",
        "брата",
        "ім'я",
        "імені",
        "зброя",
        "зброю",
    }
)
_BUNDLE_PREV = frozenset(
    {
        "дві",
        "два",
        "три",
        "кілька",
        "декілька",
        "розв'яжи",
        "розв'язати",
        "зв'яжи",
        "зв'язати",
    }
)
_BUNDLE_NEXT = frozenset(
    {
        "ключів",
        "ключа",
        "ключі",
        "гранат",
        "гранати",
        "дров",
        "дрова",
        "дротів",
        "дроти",
        "трав",
    }
)
_ZVIAZOK_FEM = {
    "зв'язку": "зв'я́зку",
    "зв'язки": "зв'я́зки",
    "зв'язків": "зв'я́зків",
    "зв'язкам": "зв'я́зкам",
    "зв'язками": "зв'я́зками",
    "зв'язках": "зв'я́зках",
}
_ZVIAZOK_MASC = {
    "зв'язку": "зв'язку́",
    "зв'язки": "зв'язки́",
    "зв'язків": "зв'язкі́в",
    "зв'язкам": "зв'язка́м",
    "зв'язками": "зв'язка́ми",
    "зв'язках": "зв'язка́х",
}
_LOCK_BEFORE_ZAMOK = frozenset(
    {
        "зламати",
        "зламаю",
        "зламаєш",
        "зламає",
        "зламаємо",
        "зламайте",
        "відімкни",
        "відімкнути",
        "відімкну",
        "відчини",
        "відчинити",
        "відчиню",
        "ключ",
        "ключем",
        "ключі",
        "свічка",
    }
)
_CASTLE_BEFORE_ZAMOK = frozenset(
    {
        "відбудовувати",
        "відбудувати",
        "відбити",
        "відіб'ємо",
        "фортеця",
        "фортеці",
    }
)


def _reaccent_context_homonyms(text: str) -> str:
    """Override Stanza/dict when nearby words pick the rare reading."""
    if not text:
        return text
    matches = list(_WORD_RE.finditer(text))
    if not matches:
        return text

    plains = [_casefold_key(match.group(0)) for match in matches]
    out: list[str] = []
    last = 0
    for i, match in enumerate(matches):
        word = match.group(0)
        prev = plains[i - 1].split("-")[-1] if i else ""
        nxt = plains[i + 1].split("-")[0] if i + 1 < len(matches) else ""

        if "-" in strip_stress_marks(word):
            stems = word.split("-")
            rewritten: list[str] = []
            stem_prev = prev
            for stem in stems:
                plain = _casefold_key(stem)
                if plain == "коли" and stem_prev in _DRINK_BEFORE_KOLI:
                    rewritten.append(_match_case(stem, "ко́ли"))
                else:
                    rewritten.append(stem)
                stem_prev = plain
            word = "-".join(rewritten)

        plain = _casefold_key(word)
        if plain == "коли" and prev in _DRINK_BEFORE_KOLI:
            word = _match_case(word, "ко́ли")
        elif plain in {"яка", "яку"} and prev in _YAK_ANIMAL_PREV:
            word = _match_case(word, "я́ка" if plain == "яка" else "я́ку")
        elif plain == "батьків" and nxt in _BATKIV_ADJ_NEXT:
            word = _match_case(word, "ба́тьків")
        elif plain in _ZVIAZOK_FEM:
            target = (
                _ZVIAZOK_FEM[plain]
                if prev in _BUNDLE_PREV or nxt in _BUNDLE_NEXT
                else _ZVIAZOK_MASC[plain]
            )
            word = _match_case(word, target)
        elif plain == "замок":
            if prev in _LOCK_BEFORE_ZAMOK:
                word = _match_case(word, "замо́к")
            elif prev in _CASTLE_BEFORE_ZAMOK or (
                strip_stress_marks(word)[:1].isupper() and strip_stress_marks(word)[1:].islower()
            ):
                word = _match_case(word, "за́мок")

        out.append(text[last : match.start()])
        out.append(word)
        last = match.end()
    out.append(text[last:])
    return "".join(out)


GIVEN_MODES = ("words", "text")


def apply_stress_marks(
    text: str,
    *,
    on_ambiguity: str = "skip",
    disambiguation: str = "dictionary",
    lexicon: dict[str, str] | None = None,
    prefer_cpu: bool = True,
    force: bool = False,
    given: str = "words",
) -> str:
    """Return ``text`` with a combining acute after every stressed vowel.

    Text is normalised (apostrophes, spacing acute) first.

    ``lexicon`` is the override map from :func:`load_lexicon`; ``None`` means
    the built-in lexicon, ``{}`` means none. It is applied after the dictionary
    and wins on a whole-word match.

    ``disambiguation`` defaults to dictionary lookup rather than the library's
    ``auto``: ``auto`` silently switches to Stanza when that package happens to
    be installed, so the same sentence would be marked differently on two
    machines. ``"stanza"`` resolves heteronyms from context and is the better
    choice for synthesis-only use (``pip install 'uk-stress[stanza]'``).

    Marks already in the text (``given``):

    - ``"words"`` (default): a word that carries a mark keeps it exactly; every
      other word is marked as usual. Use it for input where a person marked a
      few words by hand.
    - ``"text"``: any mark in the text means it was marked before; only the
      lexicon and context rules run over it, so repeated passes over a dataset
      are idempotent and earlier fixes are not undone.

    ``force`` drops all existing marks and marks the text from scratch.
    """
    if given not in GIVEN_MODES:
        raise ValueError(f"given must be one of {GIVEN_MODES}, got {given!r}")
    if not text.strip():
        return text

    text = normalize_uk_text(text)
    if lexicon is None:
        lexicon = load_lexicon()
    if force:
        text = strip_stress_marks(text)
    elif has_stress_marks(text) and given == "text":
        return _reaccent_context_homonyms(apply_lexicon(text, lexicon))

    plain = strip_stress_marks(text)
    stressify = _stressifier(on_ambiguity, disambiguation, prefer_cpu)
    marked = _reaccent_context_homonyms(apply_lexicon(stressify(plain), lexicon))
    if plain == text:
        return marked
    return _restore_given_words(text, marked)


def _restore_given_words(original: str, marked: str) -> str:
    """Put back every word of ``original`` that carried a mark.

    ukrainian-word-stress reads U+0301 as a word break, so a marked word would
    be looked up in pieces; the caller marks the clean text and this puts the
    given words back. Marking only adds or moves accents, so the words line up
    one to one; if they do not, the original is returned unchanged.
    """
    given = [m.group(0) for m in _WORD_RE.finditer(original)]
    found = list(_WORD_RE.finditer(marked))
    if len(given) != len(found) or any(
        _casefold_key(g) != _casefold_key(f.group(0)) for g, f in zip(given, found)
    ):
        _LOGGER.warning("stress: could not line up marked words, keeping the input: %r", original[:80])
        return original
    out: list[str] = []
    last = 0
    for word, match in zip(given, found):
        out.append(marked[last : match.start()])
        out.append(word if COMBINING_ACUTE in word else match.group(0))
        last = match.end()
    out.append(marked[last:])
    return "".join(out)
