# Berri — Junior Project app

Mobile app (phone + tablet) for the Children's Social-Emotional and Creativity Development Platform.

- **App:** React Native with **Expo**, written in **JavaScript** (`mobile/`)
- **Central Backend:** Python **FastAPI** (`berri-central-backend/`). The app talks only to this. See its own README.
- **Stand-in Paths:** Python **FastAPI** + SQLite (`path-standins/`). The prototype's Path 1 (quiz, stories) and Path 2 (drawing) logic, run behind the Path contract until the Path teams deliver their real services.
- **AI:** not connected yet. Story generation, answer scoring and drawing feedback go through *mock* providers that can be swapped for real ones later.

---

## 1. Run it (Windows)

You need: **Python** (or Anaconda), **Node.js LTS**, and the **Expo Go** app on your phone. Phone and laptop on the **same Wi-Fi**.

1. Double-click **`1-setup.bat`** (first time only; needs internet; takes a few minutes).
2. Double-click **`2-start.bat`**. Four windows open:
   - **Berri Central Backend**: the API the app uses, on port 8000.
   - **Berri Path 1 / Path 2 (stand-in)**: on ports 8001 and 8002, reachable from this laptop only.
   - **Berri app**: shows a **QR code**.
3. Open **Expo Go** on the phone and scan the QR code (on iPhone, scan with the Camera app).

Checks:

- On the laptop, http://localhost:8000/docs shows every API route, and you can try them there.
- On the phone's browser, `http://<laptop address>:8000/api/v1/health` should answer. `2-start.bat` prints the address. If it doesn't load, allow TCP port 8000 through **Windows Firewall** on private networks.
- If Expo Go says the SDK version doesn't match, update Expo Go from the store, then run `1-setup.bat` again.

Run the tests:

```
cd path-standins
.venv\Scripts\python.exe -m unittest discover -s tests -t .
cd ..\berri-central-backend
.venv\Scripts\python.exe -m pytest -q
```

---
## 2. What's in the app

| Area | Screens | Status |
|---|---|---|
| **Parent** | Welcome · Create an account · Log in · My children (empty and list, Log out) · Add a child · Child profile · Choose a skill · Hand over · Report | Done |
| **Path 1 · Assessment** | Quiz intro · Scenario → Answer (×6, autosaved) · All done | Done. Skills 2–4 have all six questions. Skill 1 shows "Coming soon" (see §5) |
| **Path 1 · Story Reader** | My stories · Cover (read-aloud switch) · 3–4 scenes with stepping stones · Your turn (sentence starters, friendly nudges) · Celebration · Welcome back (resume) | Done, with **sample stories** from the mock generator |
| **Path 2 · Problem Solving** | 1 Intro · 2 Assigned challenge · 3 Workspace · 4 Tools · 5 Looking at your idea · 6 Four feedback screens · 7 Edit / Try Again · 8 Challenge complete · 9 Progress · Finished all | Done, with the **mock** drawing evaluator |
| **Path 3 · Parent recommendations** | — | Not started (not designed yet) |

Path 2 edge cases from the design that are built: blank or nearly blank drawing ("Draw your idea first!", not counted as a try) · confirmation before Clear and Try Again (safe choice is the big button) · disabled Undo, Redo and Clear when they can't do anything · the eraser never touches the picture · palm and second-finger touches ignored, no zoom · rotation keeps every line in place (lines are stored in picture coordinates, 400 × 300) · auto-save and "Continue your drawing?" · first-time toolbar hint · extra line after 10 s · "We couldn't send your idea" with retry · Continue promoted after 3 tries · "You've finished all challenges for now!".

---

## 3. How the code is organised

```
berri/
├─ 1-setup.bat, 2-start.bat     ← run these
├─ berri-central-backend/      ← the API the app talks to (see its README)
├─ path-standins/              ← stand-in Path 1 and Path 2 services (old prototype backend)
│  ├─ app/
│  │  ├─ path_service.py        ← the Path contract on top of services/ (what 2-start.bat runs)
│  │  ├─ services/              ← the real logic
│  │  │   children.py  assessments.py  stories.py  challenges.py
│  │  ├─ ai/                    ← swappable AI parts
│  │  │   llm.py (text model interface + MockLLM)   evaluation.py (rubric prompt + reply checks)
│  │  │   stories.py (story generator + design-rule check)   drawing.py (drawing evaluator)
│  │  │   factory.py            ← picks which provider to use
│  │  ├─ db.py                  ← SQLite tables (berri.db is created automatically)
│  │  └─ config.py              ← settings from environment variables
│  ├─ data/
│  │  ├─ skills/*.json          ← the fixed quiz questions per skill
│  │  ├─ rubrics/               ← put the team's rubric here (template included)
│  │  ├─ stories/sample_stories.json  ← placeholder stories for the mock generator
│  │  └─ challenges.json        ← Path 2 challenges, in the order they are assigned
│  └─ tests/
└─ mobile/
   ├─ app/                      ← one file = one screen (Expo Router)
   │  ├─ index.js               ← Welcome
   │  ├─ login.js, signup.js    ← parent accounts (form in src/AuthForm.js, login kept by src/auth.js)
   │  ├─ children/              ← My children, Add a child
   │  ├─ child/[childId]/       ← profile, choose-skill, handover, stories
   │  ├─ quiz/[assessmentId].js
   │  ├─ report/[assessmentId].js
   │  ├─ story/[storyId].js     ← Story Reader
   │  └─ problem/[childId]/     ← Path 2 flow (index.js) and progress.js
   └─ src/
      ├─ theme.js               ← colours, font, sizes (design tokens)
      ├─ api.js                 ← every call to the Central Backend
      ├─ components/            ← Button, Dialog, Toast, SteppingStones, Logo…
      ├─ story/StoryPicture.js  ← placeholder scene pictures
      └─ problem/               ← DrawingCanvas, Toolbar, scenes (challenge pictures), strokes helpers
```

The app never decides anything important on its own: the **Paths** (behind the Central Backend) assign challenges, counts tries, stores answers and decides outcomes. The app only shows them.

---

## 4. Testing tips

- **See each Path 2 feedback screen.** The mock decides only by *how much* is drawn: a little → "That's okay!", more → "Interesting attempt!", more → "Great idea!", a lot → "Amazing!". To force one outcome, add `set "BERRI_MOCK_DRAWING_OUTCOME=correct"` (or `partially_correct`, `ineffective`, `incorrect`) to `2-start.bat` before the Path 2 line.
- **Start over:** close the server windows and delete `berri-central-backend\central.db`, `path-standins\path1.db` and `path-standins\path2.db`.
- **Tablet layouts:** rotate the phone (landscape uses the tablet-style side toolbar) or use a tablet.

---

## 5. What the team still needs to decide or add

1. **Rubric (Path 1, Part 2).** Copy `path-standins/data/rubrics/RUBRIC_TEMPLATE.json.example` to `<skill_id>.json` and fill it in. Until then, answers are saved as **"Waiting for rubric"** and no starting level is stored. Re-scoring saved quizzes is not exposed through the Central Backend yet.
2. **Level thresholds** in the rubric file are placeholders.
3. **Text model (LLM).** In `path-standins/app/ai/llm.py` write a class with `complete(system, prompt) -> str` that calls the API, register it in `factory.py`, and set `BERRI_TEXT_PROVIDER`. The prompt already wraps the child's answer in `<child_answer>` tags and tells the model to treat it as data; replies that are off the scale are marked **"Needs adult review"**, never guessed.
4. **Story generation (RAG + LLM).** Add a generator in `app/ai/stories.py`. Every story must pass `validate_story()` (3–4 scenes, at most 30 words each, 70–100 words).
5. **Drawing evaluation (computer vision).** Add an evaluator in `app/ai/drawing.py`. It receives the strokes; they can be drawn into an image on the server. It must return one of `correct`, `partially_correct`, `ineffective`, `incorrect`.
6. **Skill 1 questions.** `data/skills/respecting_opinions.json` has only Brian and Fred. Add the other five from `Junior Project.docx`, then set `"content_complete": true`.
7. **Scenario wording** for Skills 2–4 is the short version from the handoff notes. Check it against the Word documents.
8. **Pictures.** Quiz scenarios show a picture placeholder; story scenes and challenge pictures are simple placeholder drawings.
9. **Parent accounts** are handled by the Central Backend (email and password, 15-minute access tokens renewed automatically, Argon2 password hashes). The stand-in Paths never see parents. Not built yet: "forgot password".
10. **Not built yet:** child age, microphone answers, word-by-word read-aloud highlighting, Path 3.

Design notes: the app uses **Nunito** everywhere (the logo font). The Path 2 design used Poppins and says switching is one type-token change: `mobile/src/theme.js`.
