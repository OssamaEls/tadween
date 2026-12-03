[العربية](#arabic) | [English](#english)

<a id="arabic"></a>

<div dir="rtl">

# المقارنة: لماذا ندفع مقابل Gemini Hydrogen؟

جُرّبت النماذج كلها على درس واحد: الدرس الأول من شرح «شرح السنة» للبربهاري، ومدته 39 دقيقة ([يوتيوب](https://youtu.be/0yEmAIFRetY))، في نوفمبر 2026.

## النتيجة

| الاختيار | النموذج | تكلفة هذا الدرس | ما رأيناه |
|---|---|---|---|
| **المختار** | Gemini 4 Hydrogen | 0.46 دولار | أصاب في الأسماء وفي الحديثين أدناه، وهو الأفضل عند قراءة المشغّل |
| **التالي سحابيًّا** | Qwen 3.8 Omni Flash | 0.032 دولار | أرخص 14 مرة، لكنه أفسد الحديثين وكتب «صبط» بدل «سبط» |
| **أفضل محلي** | Cohere Transcribe Arabic | مجاني | أصاب في الأسماء وقارب في الحديثين، لكن بلا همزات ولا تنسيق، ويكتب ه بدل ة |

تكلفة النموذجين السحابيين محسوبة بطلبين مباشرين. أما الخدمة الآن فتستعمل طلبًا مجمّعًا واحدًا بنصف السعر: نحو ربع دولار لكل ساعة صوتية.

## أمثلة

| المقول | Hydrogen | Qwen السحابي | Cohere |
|---|---|---|---|
| سبط ابن الجوزي | صحيح | صبط | صحيح |
| من يعش منكم فسيرى اختلافًا كثيرًا | صحيح | انهم يعشقون فصار | صحيح في موضع من اثنين |
| لن يفلح قوم ولوا أمرهم امرأة | صحيح | يجي للعقبه ولا امرها | ولا امرهم امراه |

## النماذج المحلية

| النموذج | الثواني لكل ساعة صوتية | الكلمات المخالفة لـHydrogen |
|---|---|---|
| Cohere | 36 | 10.1% |
| Qwen3-Omni 30B | 328 | 13.1% |
| Qwen3-Omni 30B مع قائمة أسماء | 322 | 13.4% |
| Jais-ASR | 195 | 13.8% |
| Whisper large-v3 مع قائمة أسماء | 117 | 14.5% |
| Whisper large-v3 | 96 | 16.7% |

شُغّلت كلها على كرت الشاشة المدمج في Ryzen AI Max+ 395. ويخالف Qwen السحابي Hydrogen في 9% من الكلمات، وهي قريبة من مخالفة Hydrogen لتشغيله السابق في AI Studio.

وجرّبنا نماذج لغوية محلية (Qwen3 30B و80B) لتنسيق نص نموذج محلي، فنجح التنسيق، وبقي كثير من أخطاء الأسماء والأحاديث.

## حدود المقارنة: اقرأها قبل النقل عنها

- **لا يوجد تفريغ مراجَع يدويًّا.** فالنسب تقيس الاختلاف بين النماذج، لا الدقة.
- بُني الاختيار على قراءة المشغّل، وعلى أحاديث وأسماء معروفة.
- في [17 موضعًا](lecture-01/hydrogen-vs-qwen.md) اختلف Hydrogen وQwen، وهي مذكورة بأوقاتها، ولم يُسجَّل فيها حكم بعد.
- يحذف Hydrogen كلمات الحشو، وقد يحذف ملاحظات كاملة ([تفصيل من تشغيل سابق في AI Studio](lecture-01/jais-vs-ai-studio.md)).
- أُخذت قائمة الأسماء من هذا الدرس نفسه، فهي تنفع الصفوف التي استعملتها قليلًا.
- هو درس واحد لمتكلم واحد.

## الملفات

في مجلد `lecture-01` نص كل نموذج، و[الدرجات كاملة](lecture-01/scoreboard.md)، وصفحات المقارنة (بالإنجليزية). ومجلد `qwen-cloud` هو التشغيل المقارَن هنا، و`qwen-cloud-run1` تشغيل أسبق أبقى كلمات الحشو.

## لإعادة المقارنة

نزّل الصوت من يوتيوب بصيغة mp3، وثبّت `requirements-asr.txt` و`benchmark/requirements.txt`، ثم:

</div>

```bash
PYTHON=.venv/bin/python benchmark/scripts/run_local_asr_bench.sh audio.mp3 out cohere whisper
```

---

<a id="english"></a>

# Benchmark: why we pay for Gemini Hydrogen

One lecture was run through every candidate: lesson 1 of the commentary on «شرح السنة» by al-Barbahari, 39 minutes ([YouTube](https://youtu.be/0yEmAIFRetY)). November 2026.

## Result

| | Engine | Cost of this lecture | What we saw |
|---|---|---|---|
| **Chosen** | Gemini 4 Hydrogen | $0.46 | Got the names and both hadiths below right. Best by the operator's reading |
| **Next cloud option** | Qwen 3.8 Omni Flash | $0.032 | 14 times cheaper. Garbled both hadiths, wrote صبط for سبط |
| **Best local** | Cohere Transcribe Arabic | free | Names right, hadiths nearly right. No hamza, ه instead of ة, no formatting |

The cloud costs are for two direct calls. The service now uses one batch call at half price: about $0.25 per hour of audio.

## Examples

| Said | Hydrogen | Qwen cloud | Cohere |
|---|---|---|---|
| سبط ابن الجوزي | correct | صبط | correct |
| من يعش منكم فسيرى اختلافًا كثيرًا | correct | انهم يعشقون فصار | one of two correct |
| لن يفلح قوم ولوا أمرهم امرأة | correct | يجي للعقبه ولا امرها | ولا امرهم امراه |

## Local engines

| Engine | Seconds per hour of audio | Words different from Hydrogen |
|---|---|---|
| Cohere | 36 | 10.1% |
| Qwen3-Omni 30B | 328 | 13.1% |
| Qwen3-Omni 30B + name list | 322 | 13.4% |
| Jais-ASR | 195 | 13.8% |
| Whisper large-v3 + name list | 117 | 14.5% |
| Whisper large-v3 | 96 | 16.7% |

All ran on the GPU of a Ryzen AI Max+ 395. Qwen in the cloud differs from Hydrogen on 9% of words. Hydrogen differs from its own earlier AI Studio run by about the same.

We also tried local language models (Qwen3 30B and 80B) to format the text of a local engine. Formatting worked, but many wrong names and hadiths stayed wrong.

## Limits: read before quoting

- **No one has made a hand-checked transcript.** The percentages show how much engines disagree, not how accurate they are.
- The choice rests on the operator's reading and on well-known hadiths and names.
- [17 passages](lecture-01/hydrogen-vs-qwen.md) where Hydrogen and Qwen differ are listed with times. They have no recorded verdict yet.
- Hydrogen drops filler words and sometimes whole remarks: [details, from an earlier AI Studio run](lecture-01/jais-vs-ai-studio.md).
- The name list was made from this same lecture, so it helps the "+ name list" rows a little.
- It is one lecture by one speaker.

## Files

`lecture-01/` has each engine's text, the [full scores](lecture-01/scoreboard.md) and the comparisons. `qwen-cloud` is the run compared above. `qwen-cloud-run1` is an earlier run that kept filler words.

## Run it again

Download the audio from YouTube as mp3, install `requirements-asr.txt` and `benchmark/requirements.txt`, then:

```bash
PYTHON=.venv/bin/python benchmark/scripts/run_local_asr_bench.sh audio.mp3 out cohere whisper
```
