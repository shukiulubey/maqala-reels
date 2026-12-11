# ريلز «المقالة»

من كل مقالة جديدة على الموقع: فيديو عمودي تعليمي أقل من 60 ثانية، بصوت عربي وترجمة متزامنة، يُنشر تلقائياً على يوتيوب شورتس وإنستغرام ريلز. **كل شيء مجاني تماماً، بلا أي اشتراك أو مفتاح API مدفوع**: لا يوجد أي نموذج ذكاء اصطناعي في هذا المشروع — السكربت يُبنى مباشرة من نص المقالة نفسها (التي كتبها موقعك بالفعل) بقواعد ثابتة، لا باستدعاء أي نموذج جديد.

```
RSS الموقع ─► سحب المقالة ─► بناء السكربت (بلا ذكاء اصطناعي) ─► صوت edge-tts ─► قالب HTML ─► MP4 1080×1920 ─► يوتيوب + إنستغرام ─► تقرير تلغرام
   (نص + صورة)        (قواعد ثابتة من STYLE.md)         (+ توقيت الكلمات)        (Playwright)        (ffmpeg)
```

يعمل بطريقتين، اختر إحداهما:
- **GitHub Actions** (المُوصى بها، بلا سيرفر إطلاقاً) — القسم أدناه.
- **جهازك الخاص أو VPS** (systemd timer) — قسم "التشغيل على جهازك" في آخر الملف.

## لماذا لا يوجد ذكاء اصطناعي هنا؟
كانت النسخة الأولى من هذا المشروع تستعمل `claude -p` لتحويل المقالة إلى سكربت. استُبدل ذلك بالكامل بمولّد سكربت حتمي (`maqala/scriptgen.py`): يقتطع العنوان كخطّاف، ويختار جملاً من متن المقالة موزّعة على طولها (بداية ووسط ونهاية)، ويصنّفها (رقم/اقتباس/فكرة) بتعابير نمطية بسيطة، كله محسوب بلا أي استدعاء شبكي لنموذج. الفائدة: صفر تكلفة، صفر حدود استخدام يومية، وصفر خطر حقن تعليمات داخل نص المقالة (لا يوجد نموذج ليُحقن فيه أصلاً). موقعك نفسه يستعمل الذكاء الاصطناعي لكتابة المقالة أصلاً؛ هذا المشروع يعيد استخدام ذلك النص فقط.

## الإعداد: ثلاث مراحل، كل واحدة تعمل وحدها

المستودع **عام** (Public): تشغيل مجاني بلا حد، والأسرار لا يراها أحد. كل الأسرار تُضاف من:
**Settings → Secrets and variables → Actions → New repository secret**

### المرحلة 1: تلغرام (دقيقتان) ← يبدأ العمل فوراً
| السرّ | القيمة |
|---|---|
| `TELEGRAM_BOT_TOKEN` | توكن البوت (نفس بوت موقعك) |
| `TELEGRAM_CHAT_ID` | معرّف محادثتك أو قناتك |

بعد أول تشغيل تصلك على تلغرام **معاينة بالصوت** لأحدث مقالة. المقالات القديمة لا تتحول لفيديوهات، فقط الجديدة من الآن. بلا يوتيوب أو إنستغرام بعد، كل فيديو جديد يصلك على تلغرام فقط.

### المرحلة 2: يوتيوب (10 دقائق، مرة واحدة)
1. [Google Cloud Console](https://console.cloud.google.com/) → أنشئ مشروعاً → **APIs & Services → Library** → فعّل **YouTube Data API v3**.
2. **OAuth consent screen** → External → أكمل الاسم وبريدك → ثم **Publish app** (حالة **In production**). لو بقي على Testing ينقطع الربط كل 7 أيام.
3. **Credentials → Create credentials → OAuth client ID** → النوع **TVs and Limited Input devices** → نزّل ملف JSON.
4. أضف سرّاً اسمه `YOUTUBE_CLIENT_SECRET_JSON` والصق فيه محتوى الملف كاملاً.
5. خلال نصف ساعة يصلك على تلغرام رابط ورمز: افتح الرابط من هاتفك، اكتب الرمز، اختر القناة ووافق (قد تظهر "Google hasn't verified this app": اضغط Advanced ثم Continue، فهو تطبيقك أنت).

ملاحظة: يوتيوب يجعل فيديوهات المشاريع غير المُدقَّقة **خاصة**. قدّم نموذج التدقيق المجاني [YouTube API Services Audit](https://support.google.com/youtube/contact/yt_api_form)، وحتى يُقبل حوّل الفيديو لعام من YouTube Studio.

### المرحلة 3: إنستغرام (10 دقائق، مرة واحدة)
1. حوّل الحساب إلى **احترافي** (Creator أو Business) من إعدادات إنستغرام.
2. [Meta for Developers](https://developers.facebook.com/apps) → Create app → أضف منتج **Instagram** → **API setup with Instagram login**.
3. في قسم Generate access tokens: أضف حسابك واضغط **Generate token** بعد الموافقة.
4. أضف سرّاً اسمه `IG_ACCESS_TOKEN` والصق التوكن. التجديد كل 20 يوماً تلقائي، ورقم الحساب يُعرف تلقائياً.

### متى يعمل وكيف تتحكم به
- تلقائياً كل 30 دقيقة (قد يتأخر GitHub بضع دقائق).
- لمعاينة أي مقالة: **Actions → reels → Run workflow** والصق رابطها.
- الإيقاف: **Actions → reels → ⋯ → Disable workflow**.
- اختياري: `FEED_URL` (الافتراضي `https://elmakale.net.sy/feed`)، `MAX_PER_RUN` (الافتراضي 2).

### الموسيقى
ضع مقاطع خالية من الحقوق في `assets/music/calm` و`neutral` و`energetic` (YouTube Audio Library أو Pixabay Music). الأخبار الحزينة تُنتج بلا موسيقى.

## كيف تُحفظ الحالة
كل تشغيل يبدأ على جهاز نظيف، لذلك يُحفظ ملف واحد **مشفّر** في فرع اسمه `state`: قائمة المقالات المنجزة (لمنع التكرار) وتوكنات إنستغرام ويوتيوب المجدَّدة. مفتاح التشفير هو توكن تلغرام (أو سرّ `STATE_KEY` إن أضفته). إن غيّرت توكن تلغرام تبدأ الحالة من جديد: يصلك رمز ربط يوتيوب مرة أخرى، ولا تتكرر الفيديوهات القديمة.

## الأوامر (إن شغّلتها يدوياً من جهازك)
| الأمر | ماذا يفعل |
|---|---|
| `reel.py poll` | يفحص RSS، ويحوّل المقالات الجديدة وينشرها |
| `reel.py make URL --no-publish` | معاينة مقالة واحدة دون نشر |
| `reel.py make URL` | إنتاج ونشر مقالة بعينها |
| `reel.py retry` | يعيد المحاولة للفاشل ولما نُشر على منصة واحدة فقط |
| `reel.py lesson "..."` | يضيف قاعدة دائمة لأسلوب بناء السكربت |
| `tools/stills.py work/<job>/data.json 0 3 10` | لقطات ثابتة سريعة لفحص الشكل |

## حلقة التحسين
- `style/STYLE.md`: القواعد التي يتبعها `scriptgen.py` عند اختيار واقتطاع الجمل.
- `style/LESSONS.md`: ملاحظاتك المتراكمة (حالياً مرجع للقراءة اليدوية بما أن لا نموذج يقرؤها آلياً؛ عدّل `scriptgen.py` نفسه لتطبيق درس جديد فعلياً).
- `template/brand/brand.json`: الألوان والاسم والنطاق.

## الأمان
- لا يوجد أي نموذج ذكاء اصطناعي يقرأ نص المقالة، فلا معنى لحقن تعليمات فيها أصلاً — أسوأ احتمال سكربت أقل جاذبية، لا تنفيذ أي أمر.
- الأسرار في GitHub Secrets، والتوكنات المجدَّدة مشفّرة في فرع `state` ومخفية من السجلات العامة.
- الفيديو يُرفع كـ Release مؤقت في المستودع نفسه حتى يسحبه إنستغرام، ثم يُحذف خلال دقائق.
- `edge-tts` خدمة غير رسمية مجانية قد تتوقف يوماً. البديل الجاهز بلا إنترنت: `pip install piper-tts` مع نموذج عربي مثل `ar_JO-kareem-medium`، ثم ضع مساره في `PIPER_MODEL` بالسرّ/المتغيّر المناسب.

## التشغيل على جهازك أو VPS (بديل عن GitHub Actions)
إن فضّلت التشغيل محلياً بدل GitHub Actions:
```bash
sudo apt update && sudo apt install -y ffmpeg python3-venv python3-pip git
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m playwright install --with-deps chromium
cp .env.example .env && chmod 600 .env && nano .env   # املأ القيم نفسها أعلاه، بلا GH_MEDIA_* (استعمل PUBLIC_DIR/PUBLIC_BASE_URL بدلاً منها إن كان عندك سيرفر ويب)
.venv/bin/python tools/voice_test.py all
.venv/bin/python reel.py poll --mark-existing
.venv/bin/python reel.py make "رابط-مقالة" --no-publish   # معاينة أولى قبل التفعيل الكامل
sudo cp deploy/maqala-reels.service deploy/maqala-reels.timer /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now maqala-reels.timer
```
إنستغرام بهذا الوضع يحتاج `PUBLIC_DIR`/`PUBLIC_BASE_URL` (ملف `deploy/nginx-reels.conf` جاهز) بدل `GH_MEDIA_REPO`/`GH_MEDIA_TOKEN`.
