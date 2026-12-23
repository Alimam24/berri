# متطلبات Central للتوافق مع Path 1

يستخدم Central عقد Path 1 في التنفيذ والصوت. راجع [تشغيل الخدمة](../../../DEPLOYMENT.md#add-path-1-social-skills) وإعدادات التحقق. [العقد الداخلي](../contracts/path-1.openapi.yaml) يصف واجهة الخدمة. استخدم Bearer وطابق PATH_1_SERVICE_TOKEN مع BERRI_SERVICE_TOKEN وأرسل X-Request-ID وX-Correlation-ID. مسار الصحة عام.

## التوافق في Central

1. في app/schemas/execution.py عدّل StoryView ليشمل id وchild_id وskill وstory وquestion وstatus وanswer وcreated_at وevaluation_status. احذف اعتماد title وcharacters وscenes وmood وcurrent_scene. أرسل story_progress مع story_id دون scene وعدّل اختبار رحلة القصة. حالات النشاط new وreading وanswered، وحالة التقييم null أو pending أو scored.
2. وثّق skipped_questions وcurrent_question_index القابل للقيمة null في AssessmentView. مرّر skipped صراحة في save_answer. حافظ على responses الخاصة بـ Saved. لا تحوّل الحالة evaluating إلى نجاح نهائي. تفاصيل الطلبات في [دليل الواجهات](FRONTEND_HANDOFF.md).
3. مرّر report دون params إضافية للحصول على أحدث حالة للمهارتين. استخدم result.progress عند اكتمال submit_assessment لثلاث نسب وعند story_answer لنسبة المكوّن المتأثر. يبقى output للعرض وsummary لملخص محدود. لا تخزّن الإجابات أو النصوص أو الصوت في سجل التقدّم.
4. أهداف التجربة skill.sk1_c1 وskill.sk1_c2 وskill.sk1_c3 ونظائرها لـ sk2. طابق كل هدف مع مدخل مستقل في source_objectives بسجل Path 3 عند توفره. هذه الأسماء مؤقتة حتى المطابقة. لا تحوّل الغياب إلى صفر.
5. أضف تمرير الصوت بالترخيص وربط الطفل المصرّح به، واترك التحقق من ملكية النشاط أيضاً لـ Path 1. لا ترسل الملفات داخل JSON ولا تحتفظ بها أو تسجّل محتواها. لا تُعد محاولة إرسال تسجيل تلقائياً.

## عقد الصوت الداخلي

العمليتان POST. المعاملات في عنوان الطلب هي child_id من نوع UUID وإما assessment_id الرقمي مع question_id النصي للسؤال الحالي، أو story_id الرقمي. لا تقبل عنوان ملف أو نصاً حراً للقراءة.

| المسار | الطلب | الرد |
|---|---|---|
| /v1/listen | إضافة part=story أو part=question دون جسم | audio/wav |
| /v1/transcribe | جسم ثنائي Content-Type من audio/wav أو audio/mp4 أو audio/x-m4a أو audio/webm | {"text":"..."} بلا تقييم |

الحد 1 MiB و60 ثانية للصوت المفكوك. مهلة معالجة الطلب 60 ثانية. اضبط مهلة قراءة Central لهذه المسارات بما يتناسب معها. 413 تجاوز الحد، 415 صيغة غير مقبولة، 422 تسجيل غير صالح أو صامت، 503 تعذّر تشغيل الصوت. لا تستخدم 0 كبديل عند الفشل.

## التحقق

أمر `python -m scripts.check_central` يستدعي اختبار الفريق الحالي لبدء التقييم فقط مع فحوص العقد العامة. قبل التسليم المشترك اختبر التخطّي والاستئناف، المتابعة حتى اكتمال التقييم، القصة دون مشاهد، التقرير، تمييز الصفر والغياب، عزل الأطفال وحذف البيانات، والصوت عبر Central من الموبايل. لا يُعد نجاح الفحص المحلي دليلاً على إنجاز هذه التعديلات لدى الفريق.
