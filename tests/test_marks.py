"""Tests for Ukrainian stress marking."""

from __future__ import annotations

from pathlib import Path

import pytest

from uk_stress import (
    COMBINING_ACUTE,
    apply_lexicon,
    apply_stress_marks,
    has_stress_marks,
    load_lexicon,
    normalize_uk_text,
    strip_stress_marks,
)
from uk_stress.marks import _preferred_homonym_accent

pytest.importorskip("ukrainian_word_stress")


def test_marks_are_combining_acute_not_spacing_acute() -> None:
    marked = apply_stress_marks("ліхтарик")

    # s2-pro honours U+0301 and ignores U+00B4, so the symbol choice is load-bearing.
    assert COMBINING_ACUTE in marked
    assert "\u00b4" not in marked
    assert marked.replace(COMBINING_ACUTE, "") == "ліхтарик"


def test_stress_lands_on_the_expected_vowel() -> None:
    assert apply_stress_marks("ліхтарик") == f"ліхта{COMBINING_ACUTE}рик"
    assert apply_stress_marks("ковпачків") == f"ковпачкі{COMBINING_ACUTE}в"


def test_marking_is_idempotent() -> None:
    once = apply_stress_marks("Я знайшов ліхтарик.")
    twice = apply_stress_marks(once)

    assert twice == once
    assert once.count(COMBINING_ACUTE) == twice.count(COMBINING_ACUTE)


def test_blank_text_is_passed_through() -> None:
    assert apply_stress_marks("") == ""
    assert apply_stress_marks("   ") == "   "


def test_heteronyms_stay_unmarked_by_default() -> None:
    # 'skip' is safer than guessing: an unmarked word falls back to the model's
    # own reading instead of being forced to a likely-wrong stress.
    assert not has_stress_marks(apply_stress_marks("броня"))






def test_normalize_restores_missing_apostrophes() -> None:
    assert normalize_uk_text("Памятаєте?") == "Пам'ятаєте?"
    assert normalize_uk_text("зявилася") == "з'явилася"
    assert normalize_uk_text("імя") == "ім'я"
    assert "'" in normalize_uk_text("зв’язок")  # curly → straight


def test_normalize_converts_spacing_acute_to_combining() -> None:
    assert normalize_uk_text("ліхта´рик") == f"ліхта{COMBINING_ACUTE}рик"


def test_force_remark_fills_previously_skipped_words() -> None:
    partial = f"Танцюва{COMBINING_ACUTE}ти вона не вміла"
    forced = apply_stress_marks(partial, force=True)

    assert has_stress_marks(forced)
    assert strip_stress_marks(forced) == strip_stress_marks(normalize_uk_text(partial))
    # given="text": partial marks freeze the sentence.
    assert apply_stress_marks(partial, given="text") == partial


def test_lexicon_overrides_dictionary(tmp_path: Path) -> None:
    lex = tmp_path / "lex.txt"
    lex.write_text(f"ральф\tра{COMBINING_ACUTE}льф\n", encoding="utf-8")

    marked = apply_stress_marks(
        "Ральф увійшов.",
        lexicon=load_lexicon(lex),
    )
    assert f"Ра{COMBINING_ACUTE}льф" in marked


def test_apply_lexicon_preserves_case() -> None:
    lexicon = {"ральф": f"ра{COMBINING_ACUTE}льф"}
    assert apply_lexicon("РАЛЬФ", lexicon) == f"РА{COMBINING_ACUTE}ЛЬФ"
    assert apply_lexicon("Ральф", lexicon) == f"Ра{COMBINING_ACUTE}льф"


def test_zviazok_masc_locative_prefers_final_vowel() -> None:
    parse = {
        "text": "зв'язку",
        "upos": "NOUN",
        "feats": "Animacy=Inan|Case=Loc|Gender=Masc|Number=Sing",
    }
    assert _preferred_homonym_accent(parse) == 7


def test_zviazka_fem_accusative_prefers_stem() -> None:
    parse = {
        "text": "зв'язку",
        "upos": "NOUN",
        "feats": "Animacy=Inan|Case=Acc|Gender=Fem|Number=Sing",
    }
    assert _preferred_homonym_accent(parse) == 4


def test_zviazkamy_masc_instrumental_prefers_ending() -> None:
    parse = {
        "text": "зв'язками",
        "upos": "NOUN",
        "feats": "Animacy=Inan|Case=Ins|Gender=Masc|Number=Plur",
    }
    assert _preferred_homonym_accent(parse) == 7


def test_zviazkamy_fem_instrumental_prefers_stem() -> None:
    parse = {
        "text": "зв'язками",
        "upos": "NOUN",
        "feats": "Animacy=Inan|Case=Ins|Gender=Fem|Number=Plur",
    }
    assert _preferred_homonym_accent(parse) == 4


def test_zviazok_unrelated_parse_has_no_preference() -> None:
    assert _preferred_homonym_accent({"text": "броня", "feats": "Gender=Fem"}) is None


def test_stanza_marks_na_zviazku_on_the_ending() -> None:
    stanza = pytest.importorskip("stanza")
    try:
        stanza.Pipeline(
            "uk",
            processors="tokenize,pos,mwt",
            download_method=stanza.pipeline.core.DownloadMethod.REUSE_RESOURCES,
        )
    except Exception:
        pytest.skip("Ukrainian Stanza models are not available")

    marked = apply_stress_marks(
        "Волт-Тек на зв'язку!",
        disambiguation="stanza",
        lexicon={},
    )
    assert f"зв'язку{COMBINING_ACUTE}" in marked
    assert f"зв'я{COMBINING_ACUTE}зку" not in marked


def test_stanza_keeps_zviazka_stress_on_the_stem() -> None:
    stanza = pytest.importorskip("stanza")
    try:
        stanza.Pipeline(
            "uk",
            processors="tokenize,pos,mwt",
            download_method=stanza.pipeline.core.DownloadMethod.REUSE_RESOURCES,
        )
    except Exception:
        pytest.skip("Ukrainian Stanza models are not available")

    marked = apply_stress_marks("зв'язка ключів", disambiguation="stanza", lexicon={})
    assert f"зв'я{COMBINING_ACUTE}зка" in marked


def test_stanza_marks_dating_zviazkamy_on_the_ending() -> None:
    stanza = pytest.importorskip("stanza")
    try:
        stanza.Pipeline(
            "uk",
            processors="tokenize,pos,mwt",
            download_method=stanza.pipeline.core.DownloadMethod.REUSE_RESOURCES,
        )
    except Exception:
        pytest.skip("Ukrainian Stanza models are not available")

    marked = apply_stress_marks(
        "Вона бавиться випадковими зв'язками.",
        disambiguation="stanza",
        lexicon={},
    )
    assert f"зв'язка{COMBINING_ACUTE}ми" in marked
    assert f"зв'я{COMBINING_ACUTE}зками" not in marked


def test_stanza_marks_povodylysya_on_the_stem() -> None:
    stanza = pytest.importorskip("stanza")
    try:
        stanza.Pipeline(
            "uk",
            processors="tokenize,pos,mwt",
            download_method=stanza.pipeline.core.DownloadMethod.REUSE_RESOURCES,
        )
    except Exception:
        pytest.skip("Ukrainian Stanza models are not available")

    marked = apply_stress_marks(
        "Фінн і Боббі поводилися як покидьки.",
        disambiguation="stanza",
        lexicon={},
    )
    assert f"пово{COMBINING_ACUTE}дилися" in marked
    assert f"поводи{COMBINING_ACUTE}лися" not in marked


def test_stanza_marks_cola_koly_on_the_stem() -> None:
    stanza = pytest.importorskip("stanza")
    try:
        stanza.Pipeline(
            "uk",
            processors="tokenize,pos,mwt",
            download_method=stanza.pipeline.core.DownloadMethod.REUSE_RESOURCES,
        )
    except Exception:
        pytest.skip("Ukrainian Stanza models are not available")

    marked = apply_stress_marks(
        "Дай пляшку коли. Пляшка Нука-коли.",
        disambiguation="stanza",
        lexicon={},
    )
    assert marked.count(f"ко{COMBINING_ACUTE}ли") == 2
    assert f"коли{COMBINING_ACUTE}" not in marked


def test_stanza_marks_exclamatory_yaka_on_the_ending() -> None:
    stanza = pytest.importorskip("stanza")
    try:
        stanza.Pipeline(
            "uk",
            processors="tokenize,pos,mwt",
            download_method=stanza.pipeline.core.DownloadMethod.REUSE_RESOURCES,
        )
    except Exception:
        pytest.skip("Ukrainian Stanza models are not available")

    marked = apply_stress_marks(
        "Яка жахлива людина може таке сказати?",
        disambiguation="stanza",
        lexicon={},
    )
    assert f"Яка{COMBINING_ACUTE}" in marked
    assert f"Я{COMBINING_ACUTE}ка" not in marked


def test_stanza_marks_plural_ptakhy_on_the_ending() -> None:
    stanza = pytest.importorskip("stanza")
    try:
        stanza.Pipeline(
            "uk",
            processors="tokenize,pos,mwt",
            download_method=stanza.pipeline.core.DownloadMethod.REUSE_RESOURCES,
        )
    except Exception:
        pytest.skip("Ukrainian Stanza models are not available")

    marked = apply_stress_marks(
        "Я бачила, як птахи сідали на Corvega і спалахували полум'ям.",
        disambiguation="stanza",
        lexicon={},
    )
    assert f"птахи{COMBINING_ACUTE}" in marked
    assert f"пта{COMBINING_ACUTE}хи" not in marked


def test_lexicon_file_marks_unambiguous_words() -> None:
    marked = apply_stress_marks(
        "Він сказав йому. Стіна стоїть на заході. Не хочу бути стукачем. Все скінчено. Активуйте їх. Система має працювати. Я рятував усіх. Відтоді я присягнув.",
        lexicon=load_lexicon(),
    )
    assert f"йому{COMBINING_ACUTE}" in marked
    assert f"Стіна{COMBINING_ACUTE}" in marked
    assert f"за{COMBINING_ACUTE}ході" in marked
    assert f"стукаче{COMBINING_ACUTE}м" in marked
    assert f"скі{COMBINING_ACUTE}нчено" in marked
    assert f"Активу{COMBINING_ACUTE}йте" in marked
    assert f"працюва{COMBINING_ACUTE}ти" in marked
    assert f"рятува{COMBINING_ACUTE}в" in marked
    assert f"Відто{COMBINING_ACUTE}ді" in marked


def test_lexicon_overrides_skincheno_even_when_sentence_already_marked() -> None:
    lexicon = load_lexicon()
    already = f"Все{COMBINING_ACUTE} скінчено, не буду стукачем. Активуйте їх. Має працювати. Я рятував. Відтоді."
    marked = apply_lexicon(already, lexicon)
    assert f"скі{COMBINING_ACUTE}нчено" in marked
    assert f"стукаче{COMBINING_ACUTE}м" in marked
    assert f"Активу{COMBINING_ACUTE}йте" in marked
    assert f"працюва{COMBINING_ACUTE}ти" in marked
    assert f"рятува{COMBINING_ACUTE}в" in marked
    assert f"Відто{COMBINING_ACUTE}ді" in marked


def test_lexicon_marks_tata_zhyvi_koly_zseredyny() -> None:
    marked = apply_stress_marks(
        "Пошукати маму і тата. Вони живі. Зсередини немає ручки. Витягніть мене.",
        lexicon=load_lexicon(),
    )
    assert f"та{COMBINING_ACUTE}та" in marked
    assert f"живі{COMBINING_ACUTE}" in marked
    assert f"Зсере{COMBINING_ACUTE}дини" in marked
    assert f"Ви{COMBINING_ACUTE}тягніть" in marked


def test_lexicon_marks_pokydok_vidstrilyty_and_swears() -> None:
    marked = apply_stress_marks(
        "Покидьок. Вам доведеться їх відстрілити. Нахуй і пиздець. Манда і ссикло. Ссикуняка.",
        lexicon=load_lexicon(),
    )
    assert f"По{COMBINING_ACUTE}кидьок" in marked
    assert f"відстріли{COMBINING_ACUTE}ти" in marked
    assert f"Наху{COMBINING_ACUTE}й" in marked
    assert f"пизде{COMBINING_ACUTE}ць" in marked
    assert f"Манда{COMBINING_ACUTE}" in marked
    assert f"ссикло{COMBINING_ACUTE}" in marked
    assert f"Ссикуня{COMBINING_ACUTE}ка" in marked


def test_lexicon_marks_napruzhenyi() -> None:
    marked = apply_stress_marks(
        "Напружений день у вас, чи не так?",
        lexicon=load_lexicon(),
    )
    assert f"Напру{COMBINING_ACUTE}жений" in marked
    lexicon = load_lexicon()
    already = f"Напруже{COMBINING_ACUTE}ний день."
    assert f"Напру{COMBINING_ACUTE}жений" in apply_lexicon(already, lexicon)


def test_lexicon_marks_blukachi() -> None:
    marked = apply_stress_marks(
        "Блукачі!",
        lexicon=load_lexicon(),
    )
    assert f"Блукачі{COMBINING_ACUTE}" in marked
    lexicon = load_lexicon()
    already = f"Блу{COMBINING_ACUTE}качі!"
    assert f"Блукачі{COMBINING_ACUTE}" in apply_lexicon(already, lexicon)


def test_lexicon_marks_bovdury() -> None:
    marked = apply_stress_marks(
        "Бовдури.",
        lexicon=load_lexicon(),
    )
    assert f"Бо{COMBINING_ACUTE}вдури" in marked
    lexicon = load_lexicon()
    already = f"Бовдури{COMBINING_ACUTE}."
    assert f"Бо{COMBINING_ACUTE}вдури" in apply_lexicon(already, lexicon)


def test_lexicon_marks_zamknenyi() -> None:
    marked = apply_stress_marks(
        "Заходити у замкнений простір, переповнений болотниками?",
        lexicon=load_lexicon(),
    )
    assert f"за{COMBINING_ACUTE}мкнений" in marked
    lexicon = load_lexicon()
    already = f"замкне{COMBINING_ACUTE}ний простір"
    assert f"за{COMBINING_ACUTE}мкнений" in apply_lexicon(already, lexicon)


def test_hyphen_stem_lexicon_marks_second_part() -> None:
    lexicon = load_lexicon()
    assert apply_lexicon(f"коли{COMBINING_ACUTE}-небудь", lexicon) == (
        f"коли{COMBINING_ACUTE}-не{COMBINING_ACUTE}будь"
    )
    assert apply_lexicon(f"півде{COMBINING_ACUTE}нно-західних", lexicon) == (
        f"півде{COMBINING_ACUTE}нно-за{COMBINING_ACUTE}хідних"
    )




def test_ambiguous_former_lexicon_words_are_not_forced() -> None:
    # File used to pin one reading. Dictionary may still mark its own choice;
    # we must not override it to the old lexicon form.
    marked = apply_stress_marks("гуля тома будь-кого", disambiguation="dictionary", lexicon={})
    assert "гуля" in marked
    assert f"то{COMBINING_ACUTE}ма" not in marked
    assert f"будь-кого{COMBINING_ACUTE}" not in marked


def test_strilby_genitive_prefers_the_ending() -> None:
    parse = {
        "text": "стрільби",
        "upos": "NOUN",
        "feats": "Animacy=Inan|Case=Gen|Gender=Fem|Number=Sing",
    }
    assert _preferred_homonym_accent(parse) == 8


def test_strilby_plural_prefers_the_stem() -> None:
    parse = {
        "text": "стрільби",
        "upos": "NOUN",
        "feats": "Animacy=Inan|Case=Nom|Gender=Fem|Number=Plur",
    }
    assert _preferred_homonym_accent(parse) == 4


def test_pomylky_plural_prefers_the_ending() -> None:
    parse = {
        "text": "помилки",
        "upos": "NOUN",
        "feats": "Animacy=Inan|Case=Acc|Gender=Fem|Number=Plur",
    }
    assert _preferred_homonym_accent(parse) == 7


def test_yaka_pronoun_prefers_the_ending() -> None:
    parse = {
        "text": "яка",
        "upos": "PRON",
        "feats": "Case=Nom|Gender=Fem|Number=Sing",
    }
    assert _preferred_homonym_accent(parse) == 3


def test_yaka_noun_yak_prefers_the_stem() -> None:
    parse = {
        "text": "яка",
        "upos": "NOUN",
        "feats": "Animacy=Anim|Case=Gen|Gender=Masc|Number=Sing",
    }
    assert _preferred_homonym_accent(parse) == 1


def test_ptakhy_plural_prefers_the_ending() -> None:
    parse = {
        "text": "птахи",
        "upos": "NOUN",
        "feats": "Animacy=Anim|Case=Nom|Gender=Masc|Number=Plur",
    }
    assert _preferred_homonym_accent(parse) == 5


def test_ptakhy_genitive_ptakha_prefers_the_stem() -> None:
    parse = {
        "text": "птахи",
        "upos": "NOUN",
        "feats": "Animacy=Anim|Case=Gen|Gender=Fem|Number=Sing",
    }
    assert _preferred_homonym_accent(parse) == 3


def test_zirky_plural_prefers_the_ending() -> None:
    parse = {
        "text": "зірки",
        "upos": "NOUN",
        "feats": "Animacy=Inan|Case=Nom|Gender=Fem|Number=Plur",
    }
    assert _preferred_homonym_accent(parse) == 5


def test_koly_conjunction_prefers_the_ending() -> None:
    parse = {
        "text": "коли",
        "upos": "SCONJ",
        "feats": "",
    }
    assert _preferred_homonym_accent(parse) == 4


def test_drink_koli_keeps_stem_without_stanza() -> None:
    marked = apply_stress_marks("Дай пляшку коли.", disambiguation="dictionary", lexicon={})
    assert f"ко{COMBINING_ACUTE}ли" in marked


def test_context_marks_yak_animal_on_the_stem() -> None:
    marked = apply_stress_marks("Роги яка стирчать. Дай сіна яку.", disambiguation="dictionary")
    assert f"я{COMBINING_ACUTE}ка" in marked
    assert f"я{COMBINING_ACUTE}ку" in marked


def test_context_marks_batkiv_adjective_on_the_stem() -> None:
    marked = apply_stress_marks("Це батьків дім.", disambiguation="dictionary")
    assert f"ба{COMBINING_ACUTE}тьків" in marked
    noun = apply_stress_marks("Дім батьків зруйновано.", disambiguation="dictionary")
    assert f"ба{COMBINING_ACUTE}тьків" not in noun


def test_context_marks_zviazka_bundle_on_the_stem() -> None:
    bundle = apply_stress_marks("Розв'яжи зв'язку ключів. Дві зв'язки гранат.", disambiguation="dictionary")
    assert f"зв'я{COMBINING_ACUTE}зку" in bundle
    assert f"зв'я{COMBINING_ACUTE}зки" in bundle
    radio = apply_stress_marks("Немає зв'язку з базою.", disambiguation="dictionary")
    assert f"зв'язку{COMBINING_ACUTE}" in radio


def test_context_marks_zamok_lock_vs_castle() -> None:
    lock = apply_stress_marks("Спробуй зламати замок унизу.", disambiguation="dictionary")
    assert f"замо{COMBINING_ACUTE}к" in lock
    castle = apply_stress_marks("Будемо відбудовувати Замок.", disambiguation="dictionary")
    assert f"За{COMBINING_ACUTE}мок" in castle


def test_koly_noun_cola_prefers_the_stem() -> None:
    parse = {
        "text": "коли",
        "upos": "NOUN",
        "feats": "Animacy=Inan|Case=Gen|Gender=Fem|Number=Sing",
    }
    assert _preferred_homonym_accent(parse) == 2


def test_batkiv_noun_prefers_the_ending() -> None:
    parse = {
        "text": "батьків",
        "upos": "NOUN",
        "feats": "Animacy=Anim|Case=Gen|Gender=Masc|Number=Plur",
    }
    assert _preferred_homonym_accent(parse) == 6


def test_same_particle_prefers_the_first_vowel() -> None:
    parse = {
        "text": "саме",
        "upos": "PART",
        "feats": "",
    }
    assert _preferred_homonym_accent(parse) == 2


def test_vyslukhaly_plural_prefers_the_prefix() -> None:
    parse = {
        "text": "вислухали",
        "upos": "VERB",
        "feats": "Aspect=Perf|Mood=Ind|Number=Plur|Tense=Past|VerbForm=Fin",
    }
    assert _preferred_homonym_accent(parse) == 2


def test_povodylysya_plural_prefers_the_stem() -> None:
    parse = {
        "text": "поводилися",
        "upos": "VERB",
        "feats": "Aspect=Imp|Mood=Ind|Number=Plur|Tense=Past|VerbForm=Fin",
    }
    assert _preferred_homonym_accent(parse) == 4


def test_nasypaty_infinitive_prefers_the_thematic_vowel() -> None:
    parse = {
        "text": "насипати",
        "upos": "VERB",
        "feats": "Aspect=Perf|VerbForm=Inf",
    }
    assert _preferred_homonym_accent(parse) == 6


def test_stanza_marks_pochaly_nasypaty_on_the_ending() -> None:
    stanza = pytest.importorskip("stanza")
    try:
        stanza.Pipeline(
            "uk",
            processors="tokenize,pos,mwt",
            download_method=stanza.pipeline.core.DownloadMethod.REUSE_RESOURCES,
        )
    except Exception:
        pytest.skip("Ukrainian Stanza models are not available")

    marked = apply_stress_marks(
        "щоб вони почали насипати болотникам гарячого свинцю",
        disambiguation="stanza",
        lexicon={},
    )
    assert f"насипа{COMBINING_ACUTE}ти" in marked
    assert f"наси{COMBINING_ACUTE}пати" not in marked


def test_buty_infinitive_prefers_first_vowel() -> None:
    parse = {
        "text": "бути",
        "upos": "VERB",
        "feats": "Aspect=Imp|VerbForm=Inf",
    }
    assert _preferred_homonym_accent(parse) == 2


def test_buty_without_infinitive_tag_stays_undecided() -> None:
    assert _preferred_homonym_accent({"text": "бути", "upos": "NOUN", "feats": ""}) is None


def test_overlay_file_can_still_force_a_reading(tmp_path: Path) -> None:
    lex = tmp_path / "lex.txt"
    lex.write_text(f"тома\tтома{COMBINING_ACUTE}\n", encoding="utf-8")

    marked = apply_stress_marks(
        "том тома",
        lexicon=load_lexicon(lex),
    )
    assert f"тома{COMBINING_ACUTE}" in marked


def test_apostrophe_fix_enables_dictionary_mark() -> None:
    # Broken ASR form is OOV; restored form is in the stress dictionary.
    broken = apply_stress_marks("Памятаєте той столик?")
    assert "Пам'" in broken or "Пам'" in normalize_uk_text("Памятаєте")
    assert has_stress_marks(broken)


def test_given_words_keep_their_marks_and_the_rest_is_marked() -> None:
    # A hand-marked word keeps its reading even against the dictionary.
    marked = apply_stress_marks(f"Я знайшов ліхта{COMBINING_ACUTE}рик і ковпа{COMBINING_ACUTE}чків.")

    assert f"ліхта{COMBINING_ACUTE}рик" in marked
    assert f"ковпа{COMBINING_ACUTE}чків" in marked
    assert f"ковпачкі{COMBINING_ACUTE}в" not in marked
    assert f"знайшо{COMBINING_ACUTE}в" in marked


def test_given_words_beat_the_lexicon_and_context_rules() -> None:
    lexicon = {"ральф": f"ра{COMBINING_ACUTE}льф"}
    marked = apply_stress_marks(f"Ральф{COMBINING_ACUTE} і Ральф", lexicon=lexicon)

    assert marked == f"Ральф{COMBINING_ACUTE} і Ра{COMBINING_ACUTE}льф"
    # Context would read «замо́к» after «зламати»; the given mark wins.
    assert f"за{COMBINING_ACUTE}мок" in apply_stress_marks(f"зламати за{COMBINING_ACUTE}мок")


def test_given_words_mode_is_idempotent() -> None:
    once = apply_stress_marks("Я знайшов ліхтарик у зв'язці ключів.")
    assert apply_stress_marks(once) == once


def test_given_text_lets_the_lexicon_override_marks() -> None:
    lexicon = {"ральф": f"ра{COMBINING_ACUTE}льф"}
    marked = apply_stress_marks(f"Ральф{COMBINING_ACUTE} увійшов", lexicon=lexicon, given="text")

    assert marked == f"Ра{COMBINING_ACUTE}льф увійшов"


def test_unknown_given_mode_is_rejected() -> None:
    with pytest.raises(ValueError):
        apply_stress_marks("текст", given="sentence")


def test_builtin_lexicon_is_the_default_and_empty_disables_it() -> None:
    text = "Стіна стоїть."
    assert f"Стіна{COMBINING_ACUTE}" in apply_stress_marks(text)
    assert f"Стіна{COMBINING_ACUTE}" not in apply_stress_marks(text, lexicon={})


def test_project_lexicon_is_laid_over_the_builtin(tmp_path: Path) -> None:
    lex = tmp_path / "lex.txt"
    lex.write_text(f"# project names\nра{COMBINING_ACUTE}льф\nсті{COMBINING_ACUTE}на\n", encoding="utf-8")

    merged = load_lexicon(lex)
    assert merged["ральф"] == f"ра{COMBINING_ACUTE}льф"
    assert merged["стіна"] == f"сті{COMBINING_ACUTE}на"  # project wins over the built-in стіна́
    assert merged["йому"] == f"йому{COMBINING_ACUTE}"
    assert "йому" not in load_lexicon(lex, builtin=False)
    assert load_lexicon(tmp_path / "missing.txt") == load_lexicon()


def test_builtin_lexicon_ships_with_the_package() -> None:
    from uk_stress import builtin_lexicon_path

    assert builtin_lexicon_path().is_file()
    assert all(COMBINING_ACUTE in form for form in load_lexicon().values())
