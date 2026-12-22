// Child · Path 2 Problem Solving: the whole drawing-challenge flow on one route.
// Screens: 1 Intro · 2 Assigned challenge · 3/4 Workspace + tools · 5 Processing ·
// 6 Feedback · 7 Edit / Try Again · 8 Completion · "finished all" — plus edge cases.
import { useCallback, useEffect, useRef, useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import { router, useFocusEffect, useLocalSearchParams } from 'expo-router';
import { nextSignal } from '../../../src/problem/signals';
import { Feather, MaterialCommunityIcons } from '@expo/vector-icons';
import { api } from '../../../src/api';
import { drafts, hints } from '../../../src/storage';
import { useLayout } from '../../../src/useLayout';
import {
  AppText, Button, Card, Chip, Dialog, ErrorView, IconButton, LoadingView, Screen, Toast, TopBar,
} from '../../../src/components';
import { colors } from '../../../src/theme';
import DrawingCanvas, { DrawingPreview } from '../../../src/problem/DrawingCanvas';
import Toolbar from '../../../src/problem/Toolbar';
import { Confetti, Magnifier, PopBadge, PulsingDots } from '../../../src/problem/FlowParts';
import { PICTURE_H, PICTURE_W, isNearlyBlank } from '../../../src/problem/strokes';
import { worksheetId } from '../../../src/problem/execution';

// Four outcomes → four encouraging screens. The outcome name itself is never shown.
const FEEDBACK = {
  correct: { title: 'Amazing!', message: 'You found a way to solve the problem!', icon: 'star-outline' },
  partially_correct: { title: 'Great idea!', message: 'You’re almost there. Can you improve it?', icon: 'lightbulb-on-outline' },
  incorrect: { title: 'That’s okay!', message: 'Every problem has different possibilities. Give it another try!', icon: 'refresh' },
};

const MIN_PROCESSING_MS = 1500;
const SLOW_MS = 10000;
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

export default function ProblemSolving() {
  const { childId } = useLocalSearchParams();
  return <DrawingFlow key={childId} childId={childId} />;
}

function DrawingFlow({ childId }) {
  const layout = useLayout();
  const { isTablet, isLandscape, pagePadding } = layout;

  const [phase, setPhase] = useState('loading');
  const [loadError, setLoadError] = useState(null);
  const [current, setCurrent] = useState(null); // {challenge, number, total, tries}
  const [resumeDraft, setResumeDraft] = useState(null);

  // drawing state
  const [strokes, setStrokes] = useState([]);
  const [undoStack, setUndoStack] = useState([]);
  const [redoStack, setRedoStack] = useState([]);
  const [tool, setTool] = useState('pen');
  const [bannerOpen, setBannerOpen] = useState(true);
  const [showHint, setShowHint] = useState(false);
  const [canvasArea, setCanvasArea] = useState({ w: 0, h: 0 });

  // results
  const [result, setResult] = useState(null); // {outcome, tries, promote_continue}
  const [completion, setCompletion] = useState(null); // {kind, strokes, next}
  const [slow, setSlow] = useState(false);
  const [worksheetStatus, setWorksheetStatus] = useState('loading');
  const [sendError, setSendError] = useState(null);
  const [operation, setOperation] = useState('submit_drawing');
  const running = useRef(false);

  // dialogs and toasts
  const [confirmClear, setConfirmClear] = useState(false);
  const [confirmFresh, setConfirmFresh] = useState(false);
  const [toast, setToast] = useState(null); // {message, id, duration, icon}

  const strokesRef = useRef(strokes);
  strokesRef.current = strokes;

  // ---------- loading ----------
  const load = async () => {
    setPhase('loading');
    setLoadError(null);
    try {
      setResumeDraft(null);
      const job = await api.pendingDrawing(childId);
      if (job) {
        if (!worksheetId(job.current?.challenge)) throw new Error('This worksheet is unavailable.');
        setCurrent(job.current);
        const saved = job.input.strokes || (await drafts.load(childId))?.strokes || [];
        setStrokes(saved);
        setOperation(job.input.action);
        setSendError(null);
        setPhase('pending');
        return;
      }
      const [now, draft] = await Promise.all([api.currentChallenge(childId), drafts.load(childId)]);
      setCurrent(now);
      if (now.finished) {
        setPhase('finished');
        return;
      }
      if (!worksheetId(now.challenge)) throw new Error('This worksheet is unavailable.');
      if (draft && draft.challengeId === now.challenge.id && draft.strokes && draft.strokes.length) {
        setResumeDraft(draft); // "Continue your drawing?" shows before Screen 1 and 2
      }
      setPhase('intro');
    } catch (e) {
      setLoadError(e);
      setPhase('error');
    }
  };

  useEffect(() => {
    load();
  }, [childId]);

  // Back from the Progress screen after "Next Challenge" / "Back to home".
  const onFocusRef = useRef(null);
  onFocusRef.current = () => {
    if (!nextSignal.take(childId)) return;
    if (phase === 'complete') nextChallenge();
    else if (phase === 'finished') router.back();
  };
  useFocusEffect(
    useCallback(() => {
      onFocusRef.current && onFocusRef.current();
    }, [])
  );

  const showToast = (message, opts = {}) => setToast({ message, id: Date.now(), duration: 2500, icon: 'info', ...opts });

  // ---------- drawing actions ----------
  const resetHistory = () => {
    setUndoStack([]);
    setRedoStack([]);
  };

  const applyStrokes = (next) => {
    setStrokes(next);
    if (current && current.challenge) drafts.save(childId, current.challenge.id, next); // auto-save
  };

  const commit = (next) => {
    setUndoStack((u) => [...u, strokesRef.current]);
    setRedoStack([]);
    applyStrokes(next);
  };

  const undo = () => {
    if (!undoStack.length) return;
    const prev = undoStack[undoStack.length - 1];
    setUndoStack(undoStack.slice(0, -1));
    setRedoStack([...redoStack, strokes]);
    applyStrokes(prev);
  };

  const redo = () => {
    if (!redoStack.length) return;
    const next = redoStack[redoStack.length - 1];
    setRedoStack(redoStack.slice(0, -1));
    setUndoStack([...undoStack, strokes]);
    applyStrokes(next);
  };

  const openWorkspace = async ({ keep } = {}) => {
    if (!worksheetId(current?.challenge)) return;
    setWorksheetStatus('loading');
    if (!keep) applyStrokes([]);
    resetHistory();
    setTool('pen');
    setBannerOpen(!(isLandscape && !isTablet));
    setShowHint(!(await hints.toolbarSeen()));
    setPhase('workspace');
  };

  const dismissHint = () => {
    setShowHint(false);
    hints.markToolbarSeen();
  };

  // ---------- submit ----------
  const submit = async () => {
    if (worksheetStatus !== 'ready' || !worksheetId(current?.challenge)) return;
    if (isNearlyBlank(strokes)) {
      showToast('Draw your idea first!', { duration: 3000, icon: 'edit-2' }); // not counted as a try
      return;
    }
    await runDrawing({ action: 'submit_drawing', current, strokes });
  };

  const runDrawing = async (options) => {
    if (running.current) return;
    running.current = true;
    const action = options?.action || operation;
    setOperation(action);
    setPhase('processing');
    setSlow(false);
    const slowTimer = setTimeout(() => setSlow(true), SLOW_MS);
    try {
      const [{ job, output }] = await Promise.all([api.runDrawing(childId, options), wait(MIN_PROCESSING_MS)]);
      if (job.input.action === 'complete_challenge') {
        await drafts.clear(childId);
        setCurrent(job.current);
        setCompletion(output);
        setPhase('complete');
      } else {
        setStrokes(job.input.strokes);
        setResult(output);
        setCurrent({ ...job.current, tries: output.tries });
        setPhase('feedback');
      }
    } catch (e) {
      const job = await api.pendingDrawing(childId).catch(() => null);
      if (job || e.pending) {
        setSendError(e);
        setPhase('pending');
      } else if (e.code === 'blank_drawing' || e.code === 'bad_strokes') {
        setPhase('workspace');
        setWorksheetStatus('loading');
        showToast(e.code === 'blank_drawing' ? 'Draw your idea first!' : e.message, { duration: 3000, icon: 'edit-2' });
      } else {
        setSendError(e);
        setPhase('sendFailed');
      }
    } finally {
      clearTimeout(slowTimer);
      running.current = false;
    }
  };

  // ---------- after feedback ----------
  const editDrawing = () => {
    setWorksheetStatus('loading');
    resetHistory(); // same lines, same picture; undo history restarts
    setTool('pen');
    setPhase('workspace');
    showToast('Your drawing is back!', { duration: 2000, icon: 'check' });
  };

  const startFresh = () => {
    setConfirmFresh(false);
    openWorkspace({ keep: false });
  };

  const continueOn = () => runDrawing({ action: 'complete_challenge', current });

  const nextChallenge = () => {
    const next = completion && completion.next;
    setResult(null);
    setCompletion(null);
    setStrokes([]);
    setWorksheetStatus('loading');
    if (!next || next.finished) {
      setCurrent(next);
      setPhase('finished');
    } else {
      setCurrent(next);
      if (worksheetId(next.challenge)) {
        setPhase('challenge');
      } else {
        setLoadError(new Error('This worksheet is unavailable.'));
        setPhase('error');
      }
    }
  };

  const exit = () => router.back();
  const goProgress = () => router.push(`/problem/${childId}/progress`);

  // ======================================================================
  if (phase === 'loading') return <Screen><LoadingView /></Screen>;
  if (phase === 'error') return <Screen><ErrorView error={loadError} onRetry={load} onBack={exit} /></Screen>;

  const challenge = current && current.challenge;

  // ---------- Screen 1 · Introduction ----------
  if (phase === 'intro') {
    const collageW = Math.min(isLandscape ? layout.width * 0.4 : layout.width - pagePadding * 2 - 40, isTablet ? 460 : 300);
    const text = (
      <View style={isLandscape ? { flex: 1 } : undefined}>
        <AppText variant="display" center={!isLandscape} style={{ marginTop: isLandscape ? 0 : 16 }}>
          Problem Solvers!
        </AppText>
        <AppText variant="body" center={!isLandscape} style={{ marginTop: 8 }}>
          Look at the picture, think of an idea, and draw it to solve the problem!
        </AppText>
        <View style={styles.steps}>
          {[['eye', 'Look'], ['edit-2', 'Draw'], ['send', 'Share']].map(([icon, label], i) => (
            <View key={label} style={styles.step}>
              <View style={styles.stepIcon}>
                <Feather name={icon} size={24} color={colors.primaryDark} />
              </View>
              <AppText variant="caption" color={colors.inkMuted} style={{ marginTop: 4 }}>
                {i + 1}
              </AppText>
              <AppText variant="label">{label}</AppText>
            </View>
          ))}
        </View>
        {isLandscape ? <Button title="Start" icon="arrow-right" onPress={() => setPhase('challenge')} style={{ marginTop: 20 }} /> : null}
      </View>
    );
    return (
      <Screen wide={isLandscape}>
        <TopBar onExit={exit} />
        <View style={[{ flex: 1, justifyContent: 'center' }, isLandscape && { flexDirection: 'row', alignItems: 'center', gap: 32 }]}>
          <DrawingPreview scene={worksheetId(challenge)} width={collageW} />
          {text}
        </View>
        {!isLandscape ? (
          <View style={{ paddingBottom: 16 }}>
            <Button title="Start" icon="arrow-right" onPress={() => setPhase('challenge')} />
          </View>
        ) : null}
        <Dialog
          visible={!!resumeDraft}
          title="Continue your drawing?"
          message={`You were working on “${challenge ? challenge.title : ''}”.`}
          safeLabel="Continue drawing"
          onSafe={() => {
            const d = resumeDraft;
            setResumeDraft(null);
            setStrokes(d.strokes);
            openWorkspace({ keep: true });
          }}
          otherLabel="Start fresh"
          onOther={() => {
            setResumeDraft(null);
            drafts.clear(childId);
            openWorkspace({ keep: false }); // same challenge, clean canvas
          }}
        >
          {resumeDraft ? (
            <View style={{ marginTop: 16, alignItems: 'center' }}>
              <DrawingPreview scene={challenge.scene} strokes={resumeDraft.strokes} width={220} />
            </View>
          ) : null}
        </Dialog>
      </Screen>
    );
  }

  // ---------- Screen 2 · Assigned challenge (the system chose it; no list, no skip) ----------
  if (phase === 'challenge') {
    const picW = isLandscape ? Math.min(layout.width * 0.5, (layout.height - 140) * (PICTURE_W / PICTURE_H)) : layout.width - pagePadding * 2;
    return (
      <Screen wide={isLandscape}>
        <TopBar onExit={exit}>
          <Chip label={`Challenge ${current.number} of ${current.total}`} />
        </TopBar>
        <View style={[{ flex: 1, justifyContent: 'center' }, isLandscape && { flexDirection: 'row', alignItems: 'center', gap: 28 }]}>
          <DrawingPreview scene={challenge.scene} width={Math.min(picW, isTablet ? 640 : 520)} />
          <View style={[isLandscape ? { flex: 1 } : { marginTop: 20 }]}>
            <View style={{ flexDirection: 'row', alignItems: 'flex-start' }}>
              <MaterialCommunityIcons name="lightbulb-on-outline" size={32} color={colors.primary} style={{ marginRight: 10, marginTop: 2 }} />
              <AppText variant="heading" style={{ flex: 1, fontSize: isTablet ? 32 : 24, lineHeight: isTablet ? 40 : 30 }}>
                {challenge.instruction}
              </AppText>
            </View>
            {isLandscape ? <Button title="Start Drawing" icon="edit-2" onPress={() => openWorkspace()} style={{ marginTop: 24 }} /> : null}
          </View>
        </View>
        {!isLandscape ? (
          <View style={{ paddingBottom: 16 }}>
            <Button title="Start Drawing" icon="edit-2" onPress={() => openWorkspace()} />
          </View>
        ) : null}
      </Screen>
    );
  }

  // ---------- Screens 3 + 4 · Drawing workspace ----------
  if (phase === 'workspace') {
    const sideTools = isLandscape;
    const canvasW = canvasArea.w
      ? Math.max(100, Math.floor(Math.min(canvasArea.w, canvasArea.h * (PICTURE_W / PICTURE_H))) - 4)
      : 0;
    const toolbar = (
      <Toolbar
        tool={tool}
        setTool={setTool}
        canUndo={undoStack.length > 0}
        canRedo={redoStack.length > 0}
        canClear={strokes.length > 0}
        onUndo={undo}
        onRedo={redo}
        onClear={() => setConfirmClear(true)}
        vertical={sideTools}
        isTablet={isTablet}
      />
    );
    const submitBtn = <Button title={isLandscape && !isTablet ? 'Submit' : 'Submit Solution'} icon="send"
      disabled={worksheetStatus !== 'ready'} onPress={submit} />;
    const banner = bannerOpen ? (
      <View style={styles.banner}>
        <MaterialCommunityIcons name="lightbulb-on-outline" size={26} color={colors.primaryDark} />
        <AppText variant="label" style={{ flex: 1, marginLeft: 10 }} numberOfLines={2}>
          {challenge.instruction}
        </AppText>
        <IconButton icon="chevron-up" label="Hide instruction" onPress={() => setBannerOpen(false)} size={44} />
      </View>
    ) : (
      <Button title="Show instruction" variant="soft" icon="chevron-down" onPress={() => setBannerOpen(true)} style={{ alignSelf: 'center', minHeight: 48 }} />
    );

    const canvas = (
      <View
        style={{ flex: 1, alignItems: 'center', justifyContent: 'center' }}
        onLayout={(e) => setCanvasArea({ w: e.nativeEvent.layout.width, h: e.nativeEvent.layout.height })}
      >
        {canvasW ? <DrawingCanvas key={challenge.id} scene={worksheetId(challenge)} strokes={strokes} tool={tool}
          onCommit={commit} width={canvasW} onWorksheetStatus={setWorksheetStatus} /> : null}
        {showHint ? (
          <Pressable style={styles.hintCover} onPress={dismissHint} accessibilityRole="button" accessibilityLabel="Close the tools hint">
            <View style={[styles.hint, sideTools ? { left: 8, top: 8 } : { bottom: 8 }]}>
              <AppText variant="label">Your drawing tools</AppText>
              <AppText variant="small" style={{ marginTop: 4 }}>
                Draw with the Pen. Made a mistake? Use the Eraser or Undo.
              </AppText>
              <Button title="Got it!" onPress={dismissHint} style={{ marginTop: 10, minHeight: 48 }} />
            </View>
          </Pressable>
        ) : null}
      </View>
    );

    return (
      <Screen wide padded={false} background={colors.surfaceTint}>
        <View style={{ flex: 1, paddingHorizontal: isLandscape ? 12 : pagePadding }}>
          <TopBar onExit={exit} right={isLandscape || isTablet ? <View style={{ width: isTablet ? 260 : 150 }}>{submitBtn}</View> : null}>
            {isLandscape ? <View style={{ flex: 1, width: '100%' }}>{banner}</View> : <Chip label={`Challenge ${current.number}`} />}
          </TopBar>
          {!isLandscape ? <View style={{ marginBottom: 8 }}>{banner}</View> : null}
          {sideTools ? (
            <View style={{ flex: 1, flexDirection: 'row', gap: 12, paddingBottom: 8 }}>
              {toolbar}
              {canvas}
            </View>
          ) : (
            <>
              {canvas}
              <View style={{ marginTop: 10 }}>{toolbar}</View>
              {!isTablet ? <View style={{ marginTop: 10, marginBottom: 8 }}>{submitBtn}</View> : <View style={{ height: 12 }} />}
            </>
          )}
        </View>
        <Toast {...(toast || {})} message={toast && toast.message} onHide={() => setToast(null)} />
        <Dialog
          visible={confirmClear}
          title="Clear your whole drawing?"
          message="The picture stays. Only your lines are removed."
          safeLabel="Keep drawing"
          onSafe={() => setConfirmClear(false)}
          otherLabel="Yes, clear it"
          onOther={() => {
            setConfirmClear(false);
            commit([]); // Undo can bring it back
          }}
        />
      </Screen>
    );
  }

  // ---------- Screen 5 · Processing ----------
  if (phase === 'processing') {
    const w = Math.min(layout.width - pagePadding * 2, isLandscape ? (layout.height - 200) * (PICTURE_W / PICTURE_H) : 560);
    return (
      <Screen>
        <View style={{ flex: 1, justifyContent: 'center', alignItems: 'center' }}>
          <View style={{ width: w }}>
            <DrawingPreview scene={challenge.scene} strokes={strokes} width={w} />
            <Magnifier travel={w} />
          </View>
          <AppText variant="title" center style={{ marginTop: 20 }}>
            {operation === 'complete_challenge' ? 'Saving your progress…' : 'Looking at your idea…'}
          </AppText>
          <AppText variant="body" color={colors.inkMuted} center>
            Your drawing is safe while we look.
          </AppText>
          <PulsingDots />
          {slow ? (
            <AppText variant="label" color={colors.primaryDark} center style={{ marginTop: 12 }}>
              Still looking… great ideas take a moment!
            </AppText>
          ) : null}
        </View>
      </Screen>
    );
  }

  // ---------- Sending failed (edge case) ----------
  if (phase === 'sendFailed' || phase === 'pending') {
    const pending = phase === 'pending';
    return (
      <Screen>
        <View style={{ flex: 1, justifyContent: 'center', alignItems: 'center' }}>
          <PopBadge icon="cloud-refresh" />
          <AppText variant="title" center style={{ marginTop: 16 }}>
            {pending ? 'Your drawing is saved' : 'Berri couldn’t finish this step'}
          </AppText>
          <AppText variant="body" color={colors.inkMuted} center style={{ marginTop: 8 }}>
            {pending ? 'Check for your result when you’re ready.' : sendError?.message || 'Try again in a moment.'}
          </AppText>
        </View>
        <View style={{ gap: 10, paddingBottom: 16 }}>
          {pending ? <Button title="Check result" icon="refresh-cw" onPress={() => runDrawing()} /> : null}
          {!pending && operation === 'complete_challenge' && result
            ? <Button title="Back to feedback" onPress={() => setPhase('feedback')} />
            : !pending && sendError?.code !== 'unsupported_result'
              ? <Button title="Back to my drawing" onPress={editDrawing} />
              : null}
          <Button title={pending ? 'Check later' : 'Go back'} variant="secondary" onPress={exit} />
        </View>
      </Screen>
    );
  }

  // ---------- Screens 6 + 7 · Feedback, Edit / Try Again ----------
  if (phase === 'feedback' && result) {
    const fb = FEEDBACK[result.outcome];
    const solved = result.outcome === 'correct';
    const promote = result.promote_continue;
    const drawW = isLandscape ? Math.min(layout.width * 0.45, (layout.height - 120) * (PICTURE_W / PICTURE_H)) : Math.min(layout.width - pagePadding * 2, 520);
    const actions = solved ? (
      <>
        <Button title="Continue" icon="arrow-right" onPress={continueOn} />
        <Button title="Edit My Drawing" variant="secondary" icon="edit-2" onPress={editDrawing} />
        <Button title="Try Again" variant="text" onPress={() => setConfirmFresh(true)} />
      </>
    ) : (
      <>
        <Button title="Edit My Drawing" icon="edit-2" onPress={editDrawing} />
        <Button title="Try Again" variant="secondary" onPress={() => setConfirmFresh(true)} />
        <Button title="Continue" variant={promote ? 'outline' : 'text'} onPress={continueOn} />
      </>
    );
    const message = (
      <View style={isLandscape ? { flex: 1 } : { alignItems: 'center' }}>
        <PopBadge icon={fb.icon} size={isTablet ? 112 : 88} />
        <AppText variant="title" center style={{ marginTop: 12 }}>
          {fb.title}
        </AppText>
        <AppText variant="body" center style={{ marginTop: 4 }}>
          {fb.message}
        </AppText>
        {promote ? (
          <Card tone="blush" style={{ marginTop: 12, padding: 14 }}>
            <AppText variant="small" center>
              You’ve worked hard on this one! Keep trying, or move on and come back later.
            </AppText>
          </Card>
        ) : null}
        {isLandscape ? <View style={{ gap: 10, marginTop: 16, alignSelf: 'stretch' }}>{actions}</View> : null}
      </View>
    );
    const drawing = (
      <View style={{ marginTop: isLandscape ? 0 : 16, alignItems: 'center' }}>
        <AppText variant="label" color={colors.inkMuted} style={{ alignSelf: 'flex-start', marginBottom: 6 }}>
          Your idea
        </AppText>
        {/* not touchable: tapping the drawing does nothing, to avoid surprises */}
        <DrawingPreview scene={challenge.scene} strokes={strokes} width={drawW} />
      </View>
    );
    return (
      <Screen scroll={!isLandscape} wide={isLandscape}>
        {solved ? <Confetti width={layout.width} /> : null}
        <TopBar onExit={exit} />
        {isLandscape ? (
          <View style={{ flex: 1, flexDirection: 'row', alignItems: 'center', gap: 28 }}>
            {drawing}
            {message}
          </View>
        ) : (
          <>
            {message}
            {drawing}
            <View style={{ gap: 10, marginTop: 20 }}>{actions}</View>
          </>
        )}
        <Toast {...(toast || {})} message={toast && toast.message} onHide={() => setToast(null)} />
        <Dialog
          visible={confirmFresh}
          title="Start with a clean page?"
          message="Your lines will be removed. The picture stays the same."
          safeLabel="Keep my drawing"
          onSafe={() => setConfirmFresh(false)}
          otherLabel="Yes, start fresh"
          onOther={startFresh}
        />
      </Screen>
    );
  }

  // ---------- Screen 8 · Challenge completion ----------
  if (phase === 'complete' && completion) {
    const solved = completion.kind === 'solved';
    const w = isLandscape ? Math.min(layout.width * 0.42, (layout.height - 120) * (PICTURE_W / PICTURE_H)) : Math.min(layout.width - pagePadding * 2 - 24, 480);
    const words = (
      <View style={isLandscape ? { flex: 1 } : { alignItems: 'center' }}>
        <PopBadge icon="star" size={isTablet ? 112 : 88} />
        <AppText variant="display" center style={{ marginTop: 12 }}>
          {solved ? 'Challenge complete!' : 'Great effort!'}
        </AppText>
        <AppText variant="body" center style={{ marginTop: 6 }}>
          {solved
            ? 'You solved it in your own way. Problem solvers keep going!'
            : 'You tried different ideas. That’s what problem solvers do!'}
        </AppText>
        <View style={{ gap: 10, marginTop: 20, alignSelf: 'stretch' }}>
          <Button title="Next Challenge" icon="arrow-right" onPress={nextChallenge} />
          <Button title="See My Progress" variant="secondary" icon="grid" onPress={goProgress} />
        </View>
      </View>
    );
    const gallery = (
      <Card style={{ padding: 12, alignItems: 'center', marginVertical: 16 }}>
        <DrawingPreview scene={challenge.scene} strokes={completion.strokes} width={w} />
        <View style={styles.ribbon}>
          <Feather name="image" size={16} color="#FFFFFF" />
          <AppText variant="caption" color="#FFFFFF" style={{ marginLeft: 6 }}>
            Added to your gallery
          </AppText>
        </View>
      </Card>
    );
    return (
      <Screen scroll={!isLandscape} wide={isLandscape}>
        <Confetti width={layout.width} />
        <TopBar onExit={exit} />
        {isLandscape ? (
          <View style={{ flex: 1, flexDirection: 'row', alignItems: 'center', gap: 28 }}>
            {gallery}
            {words}
          </View>
        ) : (
          <>
            {gallery}
            {words}
          </>
        )}
      </Screen>
    );
  }

  // ---------- No more challenges ----------
  return (
    <Screen>
      <TopBar onExit={exit} />
      <View style={{ flex: 1, justifyContent: 'center', alignItems: 'center' }}>
        <PopBadge icon="trophy-outline" />
        <AppText variant="display" center style={{ marginTop: 16 }}>
          You’ve finished all challenges for now!
        </AppText>
        <AppText variant="body" center style={{ marginTop: 8 }}>
          New challenges are on the way. Look at all the problems you solved!
        </AppText>
      </View>
      <View style={{ gap: 10, paddingBottom: 16 }}>
        <Button title="Back to home" icon="home" onPress={exit} />
        <Button title="See My Progress" variant="secondary" icon="grid" onPress={goProgress} />
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  steps: { flexDirection: 'row', justifyContent: 'center', gap: 28, marginTop: 20 },
  step: { alignItems: 'center' },
  stepIcon: { width: 56, height: 56, borderRadius: 28, backgroundColor: colors.secondary, alignItems: 'center', justifyContent: 'center' },
  banner: { flexDirection: 'row', alignItems: 'center', backgroundColor: colors.secondary, borderRadius: 18, paddingLeft: 14, paddingRight: 4, minHeight: 52 },
  hintCover: { ...StyleSheet.absoluteFillObject, alignItems: 'center', justifyContent: 'flex-end' },
  hint: { position: 'absolute', backgroundColor: colors.surface, borderRadius: 22, padding: 16, maxWidth: 340, borderWidth: 2, borderColor: colors.primary, elevation: 4 },
  ribbon: { flexDirection: 'row', alignItems: 'center', backgroundColor: colors.primaryDark, borderRadius: 999, paddingHorizontal: 12, paddingVertical: 6, marginTop: 10 },
});
