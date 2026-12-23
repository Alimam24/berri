# واجهة Path 1 للربط عبر Central

هذا وصف العقد المنفّذ في Path 1. يتصل الموبايل دائماً بـ Central بتوثيق المستخدم. لا ترسل رمز الخدمة إلى الجهاز. النماذج الكاملة في [OpenAPI](../contracts/path-1.openapi.yaml).

## تنفيذ النشاط

أرسل إلى `POST /api/v1/sessions/{session_id}/executions` معرّف طلب UUID جديداً وحقل `input` فيه إحدى العمليات التالية. عند تعذّر معرفة النتيجة أعد الطلب نفسه بنفس المعرّف والجلسة. بعد تغيير الجلسة اقرأ حالة النشاط أولاً.

| action | الحقول بجانب action | سلوك الشاشة |
|---|---|---|
| start_assessment | skill_id يساوي SK1 أو SK2 | افتح الكويز نفسه. كل سؤال يحوي id وstory وquestion. اعرضها مع الإجابة في شاشة واحدة |
| save_answer | assessment_id رقمي، question_id نص، text، skipped | أرسل نصاً مؤكداً وfalse، أو نصاً فارغاً وtrue عند Skip فقط. انتظر نجاح الحفظ قبل الانتقال |
| submit_assessment | assessment_id | بعد حفظ السادس أرسل التسليم بنفس ضغطة الزر وبمعرّف طلب مستقل. لا تكرر الحفظ إذا كان التسليم وحده ناقصاً |
| new_story | skill_id | تعيد الخدمة القصة المفتوحة أو تبدأ التوليد. عند الفشل النهائي اعرض Try Again |
| story_progress | story_id | أرسل عند فتح القصة، تتحوّل new إلى reading. لا رقم مشهد |
| story_answer | story_id وtext غير فارغ | تبقى الإجابة المؤكدة محفوظة حتى التقييم. عند نجاحه تصبح القصة answered |

للعمليات الطويلة تابع `GET /api/v1/executions/{id}` عند accepted أو processing. استرجع output عند completed. عند انقطاع الشبكة لا تتخلّ عن معرّف التنفيذ. عند failed بعد نفاد المحاولات أعد العملية بنفس المدخلات ومعرّف طلب جديد. لا تعدّل جواباً مؤكداً. إذا كانت المشكلة CONFIG_ERROR يحتاج مسؤول الخدمة إلى ضبط إعدادات التقييم.

## القراءة والاستئناف

استخدم `POST /api/v1/children/{child_id}/paths/path_1/queries` مع query وparams. اقرأ result.

| query | params | النتيجة |
|---|---|---|
| skills | {} | قائمة المهارات |
| assessment | {"assessment_id":1} | questions وanswers وskipped_questions وcurrent_question_index يبدأ من صفر. null يعني لا سؤال متبقياً |
| overview أو report | {} | skills للمهارتين وفي كل منها assessment وassessed وcomplete وcomponents. يقبل report معرّف تقييم قديم يملكه الطفل ويعيد التقرير الموحّد |
| stories | {} | قائمة مرتبة بالأحدث مع id وskill_id وstatus وcreated_at |
| story | {"story_id":1} | النص story والسؤال question وskill وstatus وanswer وevaluation_status وcreated_at ومعرّفا القصة والطفل |

قبل البدء وضّح للطفل أن Confirm & Next أو Skip نهائي. لا رجوع أو حفظ مسودة. اترك النص على الشاشة عند خطأ الشبكة. حالة in_progress تعني متابعة الإجابة أو التسليم، evaluating انتظار أو استئناف تسليم فشل تقنياً، submitted جاهزية التقرير. لا تعرض مستويات أو درجات للطفل.

اعرض القصة كاملة مع السؤال بلا عنوان مطلوب أو شخصيات أو مشاهد أو mood. لا تعتمد على رقم مشهد. عند evaluation_status=pending لا تُظهر نشاطاً جديداً للمهارة. بعد فشل التقييم يمكن إعادة إرسال النص المؤكد نفسه.

## تقرير ولي الأمر

اعرض SK1 وSK2 وثلاث نسب لكل منهما. أمثلة لمكوّنات SK1 هي إدراك اختلاف وجهات النظر وتقبّل الاختلاف والاختلاف باحترام. لمهارة SK2 اعرض الهدف المشترك والدور الشخصي وتشجيع الزملاء. لا تجمع نسب المكونات. null مع assessed=false يعني Not assessed. الصفر درجة مقاسة. اعرض Completed عند complete=true فقط. أعد القراءة عند العودة من نشاط مكتمل.

## الصوت

يمرّ الصوت عبر Central بالمسارين `/api/v1/children/{child_id}/paths/path_1/listen` و`/api/v1/children/{child_id}/paths/path_1/transcribe`. اختر زراً للقصة وآخر للسؤال. أوقف القراءة عند الخروج. اسمح بالتسجيل أو الكتابة واطلب إذن الميكروفون عند الحاجة. أرسل ملفاً ثنائياً حتى 1 MiB و60 ثانية بصيغة WAV أو M4A أو WebM. احذف التسجيل المحلي بعد المعالجة أو الإلغاء. يعيد التفريغ text قابلاً للتعديل وإعادة التسجيل. أرسل النص بعد التأكيد فقط. الصمت وفشل التفريغ لا يؤديان إلى تخطٍّ. تفاصيل المسارات الداخلية في [دليل Central](CENTRAL_CHANGES.md).
