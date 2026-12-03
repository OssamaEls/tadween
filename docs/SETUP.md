<div dir="rtl">

# التثبيت

جُرّب على لينكس (Ubuntu) مع Python 3.12، وأقل إصدار هو 3.11.

## ١. ثبّت البرامج

</div>

```bash
sudo apt install ffmpeg pandoc python3-venv
```

<div dir="rtl">

يلزم pandoc 2.19 أو أحدث. وثبّت أيضًا Google Chrome أو Chromium أو Edge، فهو الذي يصنع ملف PDF.

## ٢. ثبّت الشيفرة

</div>

```bash
git clone https://github.com/OssamaEls/tadween && cd tadween
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env && chmod 600 .env
cp config.example.toml config.toml
```

<div dir="rtl">

## ٣. املأ ملف `.env`

| المفتاح | من أين؟ |
|---|---|
| `GEMINI_API_KEY` | من aistudio.google.com، ويلزم أن يكون **مدفوعًا**، فالمجاني رفض الطلبات المجمّعة |
| `TG_API_ID` و`TG_API_HASH` | من my.telegram.org |
| `TG_BOT_TOKEN` | من BotFather، ثم أضف البوت مشرفًا في قناتك |
| `TG_TARGET_CHANNEL` | يظهر لك عند تسجيل الدخول (الخطوة ٥) |

## ٤. اختر طريقة علامات الوقت

**بدون علامات:** اجعل `enabled = false` تحت `[speech]` في `config.toml`، وانتقل إلى الخطوة ٥.

**مع العلامات:**

1. ثبّت [PyTorch](https://pytorch.org/get-started/locally/) المناسب لجهازك داخل `.venv`.
2. ثبّت المتطلبات:

</div>

```bash
.venv/bin/pip install -r requirements-asr.txt
```

<div dir="rtl">

3. اقبل شروط [نموذج Cohere](https://huggingface.co/CohereLabs/cohere-transcribe-arabic-07-2026) في Hugging Face، ثم سجّل الدخول:

</div>

```bash
.venv/bin/hf auth login
```

<div dir="rtl">

يُنزَّل النموذج (4.1 غيغابايت) عند أول استعمال. وإن لم يكن عندك كرت شاشة مناسب، فاجعل `device = "cpu"`.

## ٥. سجّل الدخول إلى تيليجرام

</div>

```bash
.venv/bin/python scripts/watch.py login
```

<div dir="rtl">

أدخل **رقم هاتفك، لا رمز البوت**، لأن البوت لا يقرأ قنوات غيرك. حسابك يقرأ فقط، والبوت هو الذي ينشر.

## ٦. جرّب ثم شغّل

الأمر الأول يعرض المقاطع والتكلفة المتوقعة فقط. والثاني يضعها في قائمة الانتظار. والثالث يفرّغها (بمقابل) وينشرها.

</div>

```bash
.venv/bin/python scripts/watch.py backfill --days 3 --dry-run
.venv/bin/python scripts/watch.py backfill --days 3
.venv/bin/python scripts/watch.py run
```

<div dir="rtl">

## ٧. اجعله يعمل دائمًا

راجع المسارين داخل الملف بعد نسخه. وأمر `enable-linger` يبقيه عاملًا بعد خروجك، والأمر الأخير يعرض السجل.

</div>

```bash
mkdir -p ~/.config/systemd/user
cp deploy/tadween.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now tadween
loginctl enable-linger "$USER"
journalctl --user -u tadween -f
```

<div dir="rtl">

## إذا حدثت مشكلة

- الأمر `watch.py status` يعرض القائمة والأخطاء.
- الأمر `watch.py retry MSG_ID` يعيد مقطعًا واحدًا، **فيدفع من جديد وينشر من جديد**.
- في بعض أجهزة AMD تتعطل بطاقة الرسوم مع نواة لينكس الحديثة. جهازنا (Ryzen AI Max+ 395 مع ROCm 7.1) تعطل على النواة 7.0 ويعمل على 6.17.
- هذا الأمر يشغّل الاختبارات، بلا شبكة ولا تكلفة:

</div>

```bash
.venv/bin/python -m unittest discover -s tests
```
