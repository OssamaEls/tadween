<div dir="rtl">

# ملف PDF

تصنع الخدمة ملفات PDF بنفسها. ولصنع ملف يدويًّا:

</div>

```bash
scripts/build-pdf.sh lesson.md -t "العنوان"
```

<div dir="rtl">

وفي ويندوز:

</div>

```powershell
./scripts/build-pdf.ps1 lesson.md -Title "العنوان"
```

<div dir="rtl">

يحوّل Pandoc النص إلى صفحة ويب، ثم يطبعها Chrome أو Chromium أو Edge بصيغة PDF. واختير المتصفح لأنه يرسم العربية رسمًا صحيحًا.

- **لتغيير الشكل:** عدّل `scripts/style.css` (حجم الورق والخط والألوان).
- **إذا ظهر خط آخر:** تحقق من الإنترنت، فخط Amiri يُنزَّل كل مرة.
- **إذا لم يُعثر على المتصفح:** اضبط المتغير `BROWSER_BIN` على مساره.

</div>
