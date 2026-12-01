# uk-stress

Ukrainian lexical stress marks for text-to-speech input.

Ukrainian stress cannot be read from spelling, so a TTS model guesses it per word
form and gets rare words, names and heteronyms wrong. Many Ukrainian TTS models
and phonemizers (StyleTTS2 with ipa-uk, fine-tuned Fish Speech / s2-pro, …) read a
combining acute **U+0301** right after the stressed vowel. `uk-stress` writes those
marks:

```python
from uk_stress import apply_stress_marks

apply_stress_marks("Я знайшов ліхтарик.")
# 'Я знайшо́в ліхта́рик.'
```

On top of [ukrainian-word-stress](https://github.com/lang-uk/ukrainian-word-stress)
it adds:

- **An override lexicon** for words the dictionary lacks or stresses wrongly
  (`стіна́`, `йому́`, colloquial and vulgar words, hyphen stems like `не́будь` that
  cover `коли́-не́будь`). Your own file is laid over it.
- **One mark per word.** Where the dictionary allows two accents (`ма́бу́ть`) a
  table of variants keeps one (`мабу́ть`).
- **Usual readings.** A heteronym nothing else resolved (`дя́кую`, `усі́`, `була́`)
  takes the reading dialogue nearly always means, from a table of defaults, and
  only if the dictionary offers that reading.
- **Homonym and context rules.** With Stanza, morphological tags pick the reading
  the dictionary cannot (`зв'язку́` connection / `зв'я́зку` bundle, `помилки́` /
  `поми́лки`, `бу́ти`). Nearby words decide many more: `зламати замо́к` /
  `відбудувати за́мок`, `пляшка ко́ли`, `до ме́не`, `ні́чого робити`, the case a
  numeral or preposition asks for (`два ро́ки`), `сам` / `са́мий`.
- **Names.** A capitalised word at the start of a sentence is read as the common
  word (`Мені`, not the place name `Ме́ні`); a name in mid-sentence keeps its own
  dictionary row.
- **Text repair** before lookup: apostrophes that ASR or OCR dropped (`памятаєте` →
  `пам'ятаєте`), curly apostrophes, a spacing acute `´` used as a stress mark.
- **Marks already in the text are kept**: a word somebody marked by hand keeps its
  reading, and the rest of the sentence is marked as usual.

## Install

Not on PyPI; install from a tag:

```sh
pip install "uk-stress @ git+https://github.com/thesydoruk/uk-stress@v0.2.0"
# with Stanza for heteronyms (~500 MB of models on first use):
pip install "uk-stress[stanza] @ git+https://github.com/thesydoruk/uk-stress@v0.2.0"
```

`ukrainian-word-stress` is pinned to an exact version: this package replaces two
of its private functions, so a new release of it needs a new release here.

## Usage

```python
from uk_stress import apply_stress_marks, load_defaults, load_lexicon, load_variants

apply_stress_marks(
    text,
    lexicon=load_lexicon("my_names.txt"),   # built-in lexicon + your file on top
    variants=load_variants(),       # None (default) is the built-in table too
    defaults=load_defaults(),       # load_defaults(builtin=False): leave heteronyms unmarked
    disambiguation="stanza",        # or "dictionary" (default)
    on_ambiguity="skip",            # unresolved heteronyms stay unmarked
    prefer_cpu=True,                # keep Stanza off the GPU your TTS model uses
    given="words",                  # see below
)
```

### Marks already in the text

| `given=` | A word with a mark | Other words |
|---|---|---|
| `"words"` (default) | kept exactly, even against the lexicon | marked as usual |
| `"text"` | lexicon and context rules may still change it | **left alone**: one mark means the text was marked before |

`"words"` fits synthesis input, where a person marks one or two words by hand.
`"text"` fits datasets that get re-marked: a second pass is a no-op apart from
lexicon fixes. `force=True` drops every mark and starts over.

### Dictionary or Stanza

`disambiguation="dictionary"` is the default because it is deterministic and needs
no models. It leaves real heteronyms unmarked (with `on_ambiguity="skip"`) and the
model guesses them. `"stanza"` resolves them from context and is the better choice
when you only synthesize. The library's own `"auto"` is not recommended: it
silently switches to Stanza when Stanza happens to be installed, so two machines
would mark the same sentence differently.

Stanza models download on first use from GitHub and Hugging Face. On a machine
without access to them, download once elsewhere:

```sh
python -c "import stanza; stanza.download('uk')"
```

and copy `~/stanza_resources` over.

### Lexicon files

One stressed form per line, or `unstressed<TAB>stressed`; `#` starts a comment.
Matching is case-insensitive and the case of the text is kept. Hyphenated words
also match stem by stem. List only words with one reading: a heteronym in the
lexicon is forced everywhere.

A trailing `*` makes a line the stem of a name: `да́ймонд*` marks Да́ймонд,
Да́ймонда, Да́ймонду (endings up to four letters), but only where nothing else has
marked the word.

```
# names
ра́льф
е́моджин*
```

### Variant and default tables

Same idea, one stressed form per line, a trailing `*` for a beginning that covers
every form starting with it (`кори́сн*`). `load_variants(path)` picks which of two
dictionary accents to keep; `load_defaults(path)` gives a heteronym its usual
reading. Either one only chooses among the accents the dictionary offers for that
word, and never overrides a reading Stanza has singled out. Your file is laid
over the built-in table and wins on a form both list.

### Noun genders

`noun_genders(text, disambiguation="stanza")` maps the start offset of each
feminine and neuter noun to `"fem"` / `"neut"`, from the same Stanza pipeline.
Number expansion uses it to write «дві дівчини», «одне запитання». Without
Stanza it returns `{}`.

### Training a model on marked text

If marked text trains a TTS model, mark the training transcripts and the
synthesis input with the same version of this package and the same settings, and
record the version with the dataset. A model learns to read the marks it was
trained on; a different lexicon at synthesis time is a train/inference mismatch.

## Development

```sh
pip install -e ".[test,stanza]"
pytest
```

Stanza tests skip themselves when Stanza or its Ukrainian models are missing.

## License

MIT. The dictionary itself comes from
[ukrainian-word-stress](https://github.com/lang-uk/ukrainian-word-stress) and is
installed from PyPI, not bundled.
