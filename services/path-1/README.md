# Berri Path 1 | المهارات الاجتماعية

**النسخة المحلية 1.0.0 • عامل واحد وSQLite**

تدعم الخدمة الكويزات والقصص والتقييم والتقدّم والصوت. يتطلب تقييم النص مفتاح JEV_API_KEY صالحاً في البيئة أو .env داخل المشروع. لم يُنسخ المفتاح من Junior. الاستدعاءات الحقيقية ترسل نص السؤال والموقف والجواب إلى Jev وقد تكلّف رسوماً. استخدم بيانات اصطناعية للتجربة. لا تستخدم بيانات أطفال حقيقية قبل مراجعة صلاحيات النشر والخصوصية.

- [العقد](contracts/path-1.openapi.yaml) و[دليل الموبايل](docs/FRONTEND_HANDOFF.md) و[تعديلات Central المطلوبة](docs/CENTRAL_CHANGES.md).
- تعالج الخدمة ست عمليات وستة استعلامات ومسارين للصوت. تتطلب جميعها رمز الخدمة، باستثناء فحص الحياة العام. لا ترسل رمز الخدمة إلى تطبيق الطفل.
- قاعدة البيانات المحلية في `local/path1.sqlite3`. اضبط PATH1_DATABASE لتغييرها. تحتوي إجابات نصية. حافظ على خصوصية هذا الملف ولا تشاركه. لا تُخزّن تسجيلات الصوت.
- تحقق من `jev_configured` في /health لمعرفة وجود الإعداد فقط. لا يختبر هذا الحقل صلاحية المفتاح.

## اختبار الذكاء الاصطناعي

يستخدم التوليد نموذج `qwen3:4b-instruct-2507-q8_0` المثبّت مسبقاً عبر Ollama. يتطلب فحص طول التعليمات الوصول إلى ملفات النموذج المحلية عبر `OLLAMA_MODELS` أو مجلد المستخدم الافتراضي. يعتمد الفحص على مُجزّئ النص من Transformers ويشغّل Ollama النموذج نفسه، لذلك لا نحتاج PyTorch. اقرأ [تفاصيل النقل والتحقق](docs/PHASE2.md).

```powershell
.\.venv\Scripts\python.exe -X utf8 -m scripts.check_ai
.\.venv\Scripts\python.exe -X utf8 -m scripts.check_ai --generate SK1
.\.venv\Scripts\python.exe -X utf8 -m scripts.check_ai --generate SK2
```

الأمر الأول يفحص الحالات محلياً. كل أمر لاحق يولّد قصة واحدة بمدخلات تجريبية ودرجات اصطناعية. لا تتصل هذه الأوامر بخدمة Jev. تُقرأ إعدادات Ollama من بيئة العملية.

## التشغيل على هذا الجهاز

من داخل مجلد المشروع في PowerShell، شغّل الأمر التالي إذا كان السيرفر متوقفاً.

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8001
```

افتح [فحص التشغيل](http://127.0.0.1:8001/health) و[واجهة التجربة](http://127.0.0.1:8001/docs). للإيقاف استخدم Ctrl+C في نافذة التشغيل. استخدم عملية واحدة فقط. يستأنف العامل العمليات غير المكتملة من قاعدة البيانات بعد إعادة التشغيل.

## إعداد نسخة جديدة

استخدم Python 3.11.9. يثبّت الملف المقفل نسخ التطوير المختبرة على Windows. متطلبات التشغيل وحدها في `requirements.txt`.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.lock
.\.venv\Scripts\python.exe -c "from pathlib import Path; import secrets; Path('.env').open('x').write('BERRI_SERVICE_TOKEN='+secrets.token_urlsafe(32)+'\n')"
```

الأمر الأخير ينشئ ملفاً جديداً فقط. لا تنشر `.env`. يتطلب التشغيل مفتاحاً صالحاً. يتقدّم متغيّر البيئة على القيمة في الملف. في مرحلة الربط الفعلي يقابل المفتاح `PATH_1_SERVICE_TOKEN` لدى Central. لم تُعدّل إعدادات الفريق. البث الحالي على 127.0.0.1 للتجربة من الجهاز نفسه.

## جرّب طلباً عبر Swagger

1. في `/docs` اختر Authorize وأدخل قيمة `BERRI_SERVICE_TOKEN` من ملفك المحلي دون كلمة Bearer. لا ترسل المفتاح للموبايل.
2. افتح `POST /v1/queries` واضغط Try it out ثم جرّب هذا الطلب.

```json
{
  "request_id": "60aabb87-6977-4807-8302-fa1c01972fe9",
  "child_id": "ad549a31-9a9c-4298-a19e-bccddbec8791",
  "query": "skills",
  "params": {}
}
```

3. جرّب `POST /v1/executions` بهذا الطلب لفتح الكويز.

```json
{
  "request_id": "330d99b2-a160-4401-a848-660f9ca037eb",
  "session_id": "8bcd0ab9-af78-48d3-8984-3c318af83c63",
  "child_id": "ad549a31-9a9c-4298-a19e-bccddbec8791",
  "child_profile": {"display_name":"Demo"},
  "input": {"action":"start_assessment","skill_id":"SK1"},
  "metadata": {}
}
```

اقرأ الكويز من `result.output`. تكرار الطلب نفسه يعيد `execution_id` نفسه. تغيير المحتوى بنفس المعرّف يعيد 409. للاستعلام عن الكويز بدّل في مثال القراءة `query` إلى `assessment` و`params` إلى `{"assessment_id":1}` مع استخدام الرقم الفعلي الذي أعادته الخدمة ومعرّف طلب جديد.

## إعداد الصوت والتحقق

من جذر المشروع شغّل الأوامر التالية. تنزيل النموذجين مطلوب مرة واحدة لكل جهاز. ملفات النماذج وتراخيصها لا تُرفع إلى Git. راجع بطاقة الصوت وشروط Piper قبل توزيع النسخة.

```powershell
.\.venv\Scripts\python.exe -m scripts.download_audio
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -X utf8 -m scripts.check_path
.\.venv\Scripts\python.exe -B -m scripts.check_central
.\.venv\Scripts\python.exe -B -m scripts.export_contract
```

يستخدم check_path قاعدة مؤقتة ويختبر التخطّي الصريح لجميع الأسئلة ثم التوليد والاستماع والتفريغ والاستئناف دون Jev. يحتاج إلى Ollama والنموذج المحلي وملفات الصوت. يتحقق `scripts.check_central` من عقد فتح التقييم عبر HTTP باستخدام قاعدة مؤقتة واختبار Central دون تشغيل خدمته. مرّر مسار مجلد Central في النسخة المستقلة. عند تشغيل الأمر من داخل مجلد الخدمة في Berri، يُستخدم مجلد `../central` تلقائياً. حدّث العقد بعد تعديل النماذج بأمر `python -m scripts.export_contract` ضمن البيئة.

## Connect to Central

The [bundled Compose override](../../DEPLOYMENT.md#add-path-1-social-skills) configures both Central processes, the shared service token, and the persistent SQLite volume. Use the settings below for a separate host process.

Start the service on port 8001 for this example. When the service runs directly on Windows, set these values in the root `.env`. Configure your service to accept the same token.

```dotenv
PATH_1_BASE_URL=http://host.docker.internal:8001
PATH_1_SERVICE_TOKEN=<your Path 1 service token>
```

Follow the [root setup](../../README.md#run-central) to start Central without a GPU. If Central is already running, apply the new configuration from the project root.

```powershell
docker compose up -d --wait central worker
```

If you run Path 1 in Compose, use its service name on the `paths` network. See the [Compose example](../../PATH_INTEGRATION.md#run-a-team-service-in-compose).

Approved Path 1 challenges use the same canonical skill IDs as scored progress in their `path_metadata.skill_id`. See [Central's seed catalog](../central/seed/challenges.json) and the [skill registry requirements](../central/docs/ASSUMPTIONS.md#release-inputs).

## Verify the handoff

Run `python -m scripts.check_central` from this directory to start an isolated Path 1 server with a disposable SQLite database and run Central's live Path 1 contract check.

To check an already running development instance, run the live contract test directly. From `services/central/`, use Python 3.11 or newer and set the service URL as seen from your test process.

```powershell
python -m pip install -r requirements-dev.txt
$env:CONTRACT_PATH_1_URL = 'http://127.0.0.1:8001'
$env:CONTRACT_PATH_1_TOKEN = '<same Path 1 service token>'
python -m pytest tests/contract -q -k 'test_live_path_service and path_1'
```

Through Central's [API docs](http://127.0.0.1:8100/docs), use a synthetic account and child. Query `skills` through `POST /api/v1/children/{child_id}/paths/path_1/queries`. Create a `path_1` session, submit an assessment or story action, and poll through Central if the response is pending. Verify that replaying the same request ID and payload returns the same execution and that deleting the child clears Path 1 data.

The [Central acceptance flow](../central/tests/integration/test_live_central.py) shows the action names and how Central submits them.

## متابعة النشاط

يعيد POST /v1/executions نتيجة فورية للبدء والحفظ أو 202 للعمليات الطويلة. اقرأ GET /v1/executions/{execution_id} حتى completed أو failed. لا تغيّر معرّف طلب انقطع ردّه. بعد فشل نهائي أعد العملية بنفس بيانات النشاط ومعرّف جديد. تبقى نتائج التقييم الناجحة محفوظة. في حال تعذّر معرفة نتيجة طلب خارجي قبل حفظها قد تتكرر مكالمة المزوّد، بينما يجري تطبيق الدرجة محلياً مرة واحدة.

يعمل الخادم بعملية واحدة على جهاز واحد. يبقى API متاحاً أثناء التقييم والتوليد عبر عامل خلفي. استعمل POST /v1/queries مع report وparams فارغة لتقرير المهارتين. استخدم DELETE /v1/children/{child_id} لمسح جميع الأنشطة والتنفيذات المحلية للطفل المحدّد.

[سجل القرارات](docs/DECISIONS.md) · [مسؤوليات الفرق](docs/CHANGES_BY_TEAM.md)

## تشغيل الحاوية

ملف Dockerfile مخصّص للخدمة وحدها. لا تُنسخ ملفات البحث أو مفاتيح البيئة أو النماذج إلى الصورة. للبناء استخدم `docker build -t berri-path1 .` من الجذر. شغّل الحاوية بعملية واحدة مع ربط مجلدات النماذج للقراءة ومجلد البيانات الدائم للكتابة. مثال PowerShell على Docker Desktop بعد تنزيل النماذج، مع تفعيل وصول الحاوية إلى Ollama المضيف.

```powershell
docker run --rm -p 127.0.0.1:8002:8001 --env-file .env -e PATH1_OLLAMA_URL=http://host.docker.internal:11434 -v "berri-path1-db:/service/local" -v "${PWD}/models:/service/models:ro" -v "${HOME}/.ollama/models:/ollama:ro" berri-path1
```

هذا المثال يستخدم قاعدة منفصلة عن قاعدة التطوير المحلية. نجح بناء الصورة من مجلد الخدمة باستخدام Docker Desktop.
