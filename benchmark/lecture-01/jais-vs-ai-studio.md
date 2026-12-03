# Jais-ASR vs Google AI Studio — barbahari-01

> Note, December 2026: the CPU run described here was replaced by a GPU run in `local/jais/`. The research notes it mentions are not in this repository.

*Run 23 November 2026. Audio: «عقيدة البربهاري [١]», 39 min 05 s, one speaker, classical lecture with Gulf colloquial asides.*

**There is no reference transcript yet**, so the numbers below measure how much the two outputs *disagree*, not how accurate either one is. Passages where they differ were checked by reading only, not by listening. The timestamps are there so someone can listen and settle each one.

## Setup

| | Jais-ASR | AI Studio (Gemini) |
|---|---|---|
| Model | `IFM/Jais-ASR` bf16 (rev `1323995`), Transformers 5.16.1 | Gemini via AI Studio (user-supplied output) |
| Hardware | CPU only (Ryzen AI Max+ 395). ROCm PyTorch segfaults on the first GPU allocation on this machine | Google cloud |
| Input | 97 chunks of 18–30 s, cut at the quietest point | Whole file |
| Time | **5.1 min for 39 min of audio** (RTF 0.13), plus 7 s model load | — |
| Output | Raw words with timestamps per chunk; no structure | Headings, paragraphs, «» quotes, vocalised ﴿verses﴾ |

Files: `local/jais/`. Scripts: `../scripts/`.

## Numbers (after normalising both sides: no Markdown, punctuation or tashkeel; unified alef/ya/ta marbuta)

| | |
|---|---|
| Words: AI Studio / Jais-ASR | 4,128 / 4,356 (Jais-ASR has **+228**, about 5.5% more) |
| Word disagreement | 19.9% (419 substitutions, 315 words only in Jais-ASR, 87 only in AI Studio) |
| Character disagreement | 11.5% |
| Qur'anic verses in AI Studio (13) | All 13 found in Jais-ASR: 9 near-identical, 4 with differing words |
| «Quotes» in AI Studio (49) | 45 near-identical in Jais-ASR, 4 partial |

## What the comparison shows

**1. AI Studio condenses; Jais-ASR stays verbatim.** Most of the extra words in Jais-ASR are real speech that Gemini dropped:
fillers and false starts («يلا», «طيب», «في في», «بارك الله فيكم»), repeated words, and sometimes whole clauses that carry content:

- 00:16:14 — «ولا أدري كان ذكرها **عبد الرقيب الإبي** في كتابه كرامات الأولياء». AI Studio left out the compiler's name.
- 00:26:17 — «مما يدل على صحة هذه، وقالوا زيادة: وكل ضلالة في النار، قالوا فيها كلام». This is the lecturer's remark on the hadith addition, and it is **missing** from AI Studio.
- 00:13:32 — a sentence summarising Badr al-Tami's rebuttal («وكانت كتابته ملخص ما في هذه الكتابة أنه رد على هذه الدعوى») is gone from AI Studio.
- 00:30:25 — the speaker's false start before «فهل أنتم مغنون عنا» was cleaned up.

The findings doc warned that the formatting pass "must not summarise". In a one-shot AI Studio prompt, transcription and formatting happen together, and the result is lightly summarised.

**2. Gemini did not invent or complete verses here.** Every verse in AI Studio's output is also in Jais-ASR's, which ran without any prompt or Qur'an context. So the speaker really recited them.

**3. Disputed verse wording (listen to settle):**

| Time | AI Studio | Jais-ASR | Note |
|---|---|---|---|
| 00:23:54 | ومن يطع الله **والرسول** | ومن يطع الله **ورسوله** | The canonical wording of 4:69 is والرسول. Either the speaker misquoted and Gemini silently corrected it (a fidelity problem), or Jais-ASR misheard |
| 00:29:59 | **إذ** تبرأ الذين اتُّبعوا | **كيف** تبرأ | Possibly the speaker's own lead-in |
| 00:30:25 | إنا كنا لكم تبعًا فهل أنتم مغنون عنا | أننا كنا لكم تبع يا الله أغنوا عنا … فهل أنتم تغنون عنا | Speaker probably restarted; Jais-ASR keeps both attempts |
| 00:34:59 | لا تقف ما ليس لك به علم | لا تقف ما ليس لك **بهين** | Jais-ASR error (به علم merged) |
| 00:35:18 | إذ يحكمان في **الحرث** | إذا حكما في **الحرب** | Jais-ASR error |

**4. Jais-ASR's weak spots are names and quoted hadith,** which the findings doc rates *critical*:

- ابن أبي يعلى → «ابن بياع على», «ابن نبي على», «وبياع على» (right only 1 time in 3)
- عقيدة الرازيين → «عقيدة ترازي»; التنوخي → «فتنوخي»; سبط ابن الجوزي → «صبط بن الجوزي»
- 00:24:18 — «من يعش منكم فسيرى اختلافًا كثيرًا» → «ها إنهم يعشكم في سير اختلاف كثيرة». A well-known hadith came out garbled.

Most other names came out right in both: Ibn Taymiyya, Ibn Mufliḥ, Ghulām Khalīl, al-Bāhilī, Ibn Baṭṭa, Ibn al-Jawzī, Ibn al-Zāghūnī, al-Dhahabī, Ibn Kathīr, Ibn Ḥajar, Badr b. ʿAlī b. Ṭāmī.

**5. Other Jais-ASR quirks.** Dialect labels vary between chunks of the same speaker (71 msa, 17 SA, **9 MR/Mauritanian**). Punctuation and tashkeel sometimes appear in plain mode (e.g. «إنّ السّمع»). Numbers are written as words («ثلاثمائة وتسعة وعشرين»), where AI Studio writes «٣٢٩ هـ».

## Takeaways for the pipeline

- Neither engine wins outright. **AI Studio** reads well and gets names right, but it drops content and may normalise quotations. **Jais-ASR** is verbatim, local, free and fast (about 5 min per lecture on CPU), but it mangles rare names and some hadith wording.
- The two complement each other. Jais-ASR's raw text is a good **omission detector** for Gemini output (step 3 "second opinion" in the findings doc), and where they disagree on a verse or hadith is exactly where a human should listen.
- Jais-ASR has no vocabulary-hint input, so glossary-based name correction would have to be a post-processing step, which the findings doc warns against doing silently.
- Next: hand-correct 2–3 excerpts of about 5 min each (including 00:23:30–00:25:00 and 00:29:30–00:35:30) as reference, then score both properly.

## Addendum: diacritized run (`--diacritics`)

This run is not included here. It took **16.2 min** (RTF 0.42, about 3× slower than plain) and fully vocalises the text. The word errors are the same as in plain mode, and the vowels are fitted to those wrong words: «ابْنُ بَيَّاعٍ عَلَاءٍ» for ابن أبي يعلى, «يَعِيشُكُمْ فِي سَيَّارَةِ اخْتِلَافٍ» for the hadith. It also hears «وَرَسُولَهُ» at 00:23:54 again; that is the same model on the same audio, not independent evidence. Diacritics make the text easier to read, but they don't improve accuracy and can make a wrong word look authoritative.
