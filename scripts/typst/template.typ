// قالب Typst لملفات التفريغ — أصله مساهمة من أحد الإخوة، مع تعديلات يسيرة.
// يُستعمل عبر scripts/build-pdf-typst.sh (pandoc -t typst --template ... ثم typst compile).

// بيانات ملف PDF (العنوان والمؤلف في خصائص الملف)
#set document(
  title: [$title$],
$if(speaker)$
  author: "$speaker$",
$endif$
)

// إعدادات الصفحة والهوامش بلون فاتح ومريح للقراءة
#set page(
  paper: "a4",
  margin: (top: 1.3cm, bottom: 1.5cm, x: 1.2cm),
  fill: rgb("#FFFDF9"),
  numbering: "١",
  number-align: center
)

// إعدادات الخط واللغة واتجاه النص العربي
#set text(
  font: ("Amiri", "Noto Naskh Arabic"),
  size: 15pt,
  lang: "ar",
  dir: rtl,
  fill: rgb("#1c1917")
)

// تنسيق الفقرات
#set par(
  justify: true,
  leading: 1.45em,
  spacing: 1.35em
)

// تمييز الآيات القرآنية المحصورة بين ﴿ ... ﴾
#show regex("﴿[^﴾]+﴾"): it => text(
  font: ("Amiri Quran", "Amiri"),
  fill: rgb("#006F29"),
  weight: "regular"
)[#it]

// تمييز متون الأحاديث والآثار والنصوص المحصورة بين « ... »
#show regex("«[^»]+»"): it => text(
  fill: rgb("#133AA8")
)[#it]

// صفحة الغلاف (تظهر المؤلف أو الشارح حسب المتوفر في MD، أو العنوان فقط إن لم يوجدا)
// صفحة الغلاف بإطار تراثي مزدوج وزوايا هندسية
#page(numbering: none, margin: 1.4cm)[
  // الإطار الخارجي
  #box(
    width: 100%,
    height: 100%,
    stroke: 2.2pt + rgb("#1b365d"),
    inset: 5pt,
    fill: rgb("#fcfbf9")
  )[
    // الإطار الداخلي
    #box(
      width: 100%,
      height: 100%,
      stroke: 0.8pt + rgb("#b45309"),
      inset: 24pt
    )[
      // زخرفة هندسية في الزوايا الأربع
      #let corner = box(width: 16pt, height: 16pt, stroke: 1.3pt + rgb("#b45309"), fill: rgb("#fcfbf9"))[
        #align(center + horizon)[#rect(width: 6pt, height: 6pt, fill: rgb("#1b365d"))]
      ]
      #place(top + right, dx: 32pt, dy: -32pt, corner)
      #place(top + left, dx: -32pt, dy: -32pt, corner)
      #place(bottom + right, dx: 32pt, dy: 32pt, corner)
      #place(bottom + left, dx: -32pt, dy: 32pt, corner)

      // حاوية العنوان والمؤلف/الشارح في منتصف الغلاف
      #align(center + horizon)[
        #block(width: 90%)[
          // عنوان الكتاب
          #text(size: 30pt, weight: "bold", fill: rgb("#1b365d"), hyphenate: false)[
            #set par(leading: 1.3em, justify: false)
            $title$
          ]

          // الفاصل الأوسط واسم المؤلف أو الشارح
$if(author)$
          #v(1.8em)
          #line(length: 45%, stroke: 1.2pt + rgb("#b45309"))
          #v(1.4em)
          #text(size: 17pt, fill: rgb("#1c1917"))[#strong[$author$]]
$endif$
$if(speaker)$
$if(author)$
          #v(0.8em)
$else$
          #v(1.8em)
          #line(length: 45%, stroke: 1.2pt + rgb("#b45309"))
          #v(1.4em)
$endif$
          #text(size: 17pt, fill: rgb("#1c1917"))[#strong[$speaker$]]
$endif$
$if(date)$
          #v(1.2em)
          #text(size: 12pt, fill: rgb("#78716c"))[$date$]
$endif$
        ]
      ]
    ]
  ]
]
#pagebreak()


// تنسيق العناوين
#show heading: set text(weight: "bold")
#show heading: set block(above: 1.7em, below: 0.9em)

// العنوان الرئيسي
#show heading.where(level: 1): it => [
  #set align(center)
  #set text(size: 21pt, fill: rgb("#1b365d"))
  #block[
    #text(fill: rgb("#b45309"), size: 21pt)[❖]
    #h(0.3em)
    #it.body
    #h(0.3em)
    #text(fill: rgb("#b45309"), size: 21pt)[❖]
  ]
  #v(1.2em)
]

// العنوان الفرعي الأول (##)
#show heading.where(level: 2): it => [
  #set text(size: 17pt, fill: rgb("#c2410c"))
  #block[
    #text(fill: rgb("#ea580c"), size: 15pt)[■]
    #h(0.4em)
    #it.body
  ]
]

// العنوان الفرعي الثاني (###)
#show heading.where(level: 3): it => [
  #set text(size: 16pt, fill: rgb("#15803d"))
  #block[
    #text(fill: rgb("#15803d"), size: 15pt)[●]
    #h(0.4em)
    #it.body
  ]
]

// تنسيق الخط العريض والمائل
#show strong: set text(weight: "bold", fill: rgb("#0c0a09"))
#show emph: it => {
  set text(style: "italic", fill: rgb("#D05D00"))
  it.body
}

// تنسيق الاقتباسات والمنقولات 
#show quote.where(block: true): it => block(
  width: 100%,
  inset: 13pt,
  radius: 5pt,
  fill: rgb("#FFF9E6"),
  stroke: (right: 3.5pt + rgb("#CFA434"))
)[
  #set text(fill: rgb("#000140"))
  #it.body
]




// تنسيق القوائم
#set list(indent: 1em, body-indent: 0.6em, marker: text(fill: rgb("#1e4d3b"))[•])
#set enum(indent: 1em, body-indent: 0.6em)

// تنسيق الجداول
#show table: set text(size: 12pt)
#set table(
  stroke: 0.6pt + rgb("#607B45"),
  inset: 8pt,
  fill: (x, y) => if y == 0 { rgb("#D2EEB8") } else if calc.odd(y) { rgb("#F9FFF2") } else { white }
)

// تنسيق الروابط
#show link: set text(fill: rgb("#1d4ed8"))

// تنسيق الكود المضمن لتحديد الجمل
#show raw.where(block: false): it => box(
  fill: rgb("#fef9c3"),
  inset: (x: 4pt, y: 1pt),
  outset: (y: 2pt),
  radius: 3pt
)[
  #set text(fill: rgb("#1c1917"))
  #it
]

#show raw.where(block: true): it => block(
  width: 100%,
  inset: 12pt,
  radius: 6pt,
  fill: rgb("#f5f5f4"),
  stroke: 0.8pt + rgb("#d6d3d1")
)[
  #set align(left)
  #set text(font: ("DejaVu Sans Mono", "Noto Naskh Arabic"), size: 10pt, dir: ltr, lang: "en")
  #it
]

// الخط الفاصل
#show line: set line(stroke: 0.8pt + rgb("#d6d3d1"))



// محتوى الكتاب القادم من ملف Markdown
$body$

// صفحة الفهرس في نهاية الكتاب
#pagebreak()
#align(center)[
  #text(size: 20pt, weight: "bold", fill: rgb("#1b365d"))[فهرس الموضوعات]
]
#v(1em)
// لا تلوين للخط المائل داخل الفهرس
#show outline.entry: it => { show emph: e => e.body; it }
#outline(title: none, indent: 1.5em)