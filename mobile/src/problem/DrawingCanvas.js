// The drawing canvas: the challenge picture (bottom layer, never changes) plus the
// child's black lines (top layer). Finger or stylus; one fixed line width; black only.
import { memo, useEffect, useMemo, useRef, useState } from 'react';
import { PanResponder, StyleSheet, View } from 'react-native';
import Svg, { Circle, G, Path } from 'react-native-svg';
import Scene from './scenes';
import { ERASER_RADIUS, HALO_WIDTH, PEN_WIDTH, PICTURE_H, PICTURE_W, eraseAt, pathFromPoints, toPicturePoint } from './strokes';
import AppText from '../components/AppText';
import { colors } from '../theme';
import { strokeMove, strokeStart, strokeStop } from '../play/sound';

function Lines({ strokes, color, width }) {
  return (
    <G>
      {strokes.map((s, i) =>
        s.length === 1 ? (
          <Circle key={i} cx={s[0][0]} cy={s[0][1]} r={width / 2} fill={color} />
        ) : (
          <Path
            key={i}
            d={pathFromPoints(s)}
            stroke={color}
            strokeWidth={width}
            strokeLinecap="round"
            strokeLinejoin="round"
            fill="none"
          />
        )
      )}
    </G>
  );
}

// Black lines with a white edge, so they are easy to see on dark parts such as the well.
// All edges go first, so a new line never cuts an older one.
const InkLayer = memo(function InkLayer({ strokes }) {
  return (
    <G>
      <Lines strokes={strokes} color="#FFFFFF" width={HALO_WIDTH} />
      <Lines strokes={strokes} color={colors.drawingInk} width={PEN_WIDTH} />
    </G>
  );
});

// Picture + lines, not touchable (feedback, completion and progress screens).
export function DrawingPreview({ scene, strokes = [], width }) {
  return <Preview key={scene} scene={scene} strokes={strokes} width={width} />;
}

function Preview({ scene, strokes, width }) {
  const [status, setStatus] = useState('loading');
  return (
    <View style={{ width: width || '100%', aspectRatio: PICTURE_W / PICTURE_H, borderRadius: 18, overflow: 'hidden', backgroundColor: '#FFFFFF' }}>
      <Scene name={scene} onLoad={() => setStatus('ready')} onError={() => setStatus('error')} />
      {!scene || status === 'error' ? <AppText center>Worksheet unavailable</AppText> : null}
      {status === 'ready' ? (
        <View style={StyleSheet.absoluteFill} pointerEvents="none">
          <Svg width="100%" height="100%" viewBox={`0 0 ${PICTURE_W} ${PICTURE_H}`}>
            <InkLayer strokes={strokes} />
          </Svg>
        </View>
      ) : null}
    </View>
  );
}

export default function DrawingCanvas({ scene, strokes, tool, onCommit, width, onWorksheetStatus }) {
  const height = (width * PICTURE_H) / PICTURE_W;
  const [live, setLive] = useState(null); // pen line being drawn now
  const [preview, setPreview] = useState(null); // lines while the eraser is moving
  const [eraser, setEraser] = useState(null); // eraser position, for the dashed circle
  const [worksheet, setWorksheet] = useState('loading');

  // Latest values for the touch handlers (created once).
  const ref = useRef({});
  ref.current.strokes = strokes;
  ref.current.tool = tool;
  ref.current.onCommit = onCommit;
  ref.current.width = width;
  const work = useRef({ live: null, preview: null, lastEraser: null, active: false });

  const toPicture = (evt) => {
    return toPicturePoint(evt.nativeEvent.locationX, evt.nativeEvent.locationY, ref.current.width);
  };

  const eraseLine = (lines, from, to) => {
    // erase along the movement so fast swipes don't skip lines
    const dist = from ? Math.hypot(to[0] - from[0], to[1] - from[1]) : 0;
    const steps = Math.max(1, Math.ceil(dist / (ERASER_RADIUS / 2)));
    let out = lines;
    for (let i = 1; i <= steps; i += 1) {
      const t = from ? i / steps : 1;
      const x = from ? from[0] + (to[0] - from[0]) * t : to[0];
      const y = from ? from[1] + (to[1] - from[1]) * t : to[1];
      out = eraseAt(out, x, y);
    }
    return out;
  };

  useEffect(() => strokeStop, []); // the screen closed in the middle of a line

  const responder = useMemo(
    () =>
      PanResponder.create({
        // Only a single touch draws. A resting palm or a second finger is ignored (no zoom either).
        onStartShouldSetPanResponder: (e) => !e.nativeEvent.touches || e.nativeEvent.touches.length <= 1,
        onMoveShouldSetPanResponder: () => true,
        onPanResponderTerminationRequest: () => false,
        onPanResponderGrant: (e) => {
          const p = toPicture(e);
          work.current.active = true;
          strokeStart(ref.current.tool === 'eraser' ? 'erase' : 'pen');
          if (ref.current.tool === 'eraser') {
            work.current.preview = eraseLine(ref.current.strokes, null, p);
            work.current.lastEraser = p;
            setPreview(work.current.preview);
            setEraser(p);
          } else {
            work.current.live = [p];
            setLive([p]);
          }
        },
        onPanResponderMove: (e, g) => {
          if (!work.current.active || g.numberActiveTouches > 1) return;
          const p = toPicture(e);
          if (ref.current.tool === 'eraser') {
            const from = work.current.lastEraser;
            strokeMove(from ? Math.hypot(p[0] - from[0], p[1] - from[1]) : 0);
            work.current.preview = eraseLine(work.current.preview || ref.current.strokes, from, p);
            work.current.lastEraser = p;
            setPreview(work.current.preview);
            setEraser(p);
          } else if (work.current.live) {
            const last = work.current.live[work.current.live.length - 1];
            const moved = Math.hypot(p[0] - last[0], p[1] - last[1]);
            if (moved >= 1.5) {
              strokeMove(moved);
              work.current.live = [...work.current.live, p];
              setLive(work.current.live);
            }
          }
        },
        onPanResponderRelease: () => finish(),
        onPanResponderTerminate: () => finish(),
      }),
    []
  );

  function finish() {
    strokeStop();
    if (!work.current.active) return;
    work.current.active = false;
    if (ref.current.tool === 'eraser') {
      const next = work.current.preview;
      if (next && next !== ref.current.strokes) ref.current.onCommit(next);
    } else if (work.current.live && work.current.live.length) {
      ref.current.onCommit([...ref.current.strokes, work.current.live]);
    }
    work.current.live = null;
    work.current.preview = null;
    work.current.lastEraser = null;
    setLive(null);
    setPreview(null);
    setEraser(null);
  }

  return (
    <View style={styles.frame} accessible accessibilityLabel="Drawing area. Draw your idea on the picture.">
      <View style={{ width, height }}>
      <Scene name={scene} onLoad={() => { setWorksheet('ready'); onWorksheetStatus('ready'); }}
        onError={() => { setWorksheet('error'); onWorksheetStatus('error'); }} />
      {!scene || worksheet === 'error' ? <AppText center>Worksheet unavailable</AppText> : null}
      {worksheet === 'ready' ? <View style={StyleSheet.absoluteFill} pointerEvents="none"><Svg width={width} height={height} viewBox={`0 0 ${PICTURE_W} ${PICTURE_H}`}>
        <InkLayer strokes={preview || strokes} />
        {live ? <InkLayer strokes={[live]} /> : null}
        {eraser ? (
          <Circle
            cx={eraser[0]}
            cy={eraser[1]}
            r={ERASER_RADIUS}
            stroke={colors.primaryDark}
            strokeWidth={2}
            strokeDasharray="5 4"
            fill="rgba(255,255,255,0.4)"
          />
        ) : null}
      </Svg></View> : null}
      {worksheet === 'ready' ? <View style={StyleSheet.absoluteFill} {...responder.panHandlers} /> : null}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  frame: { borderRadius: 22, overflow: 'hidden', borderWidth: 2, borderColor: colors.line, backgroundColor: '#FFFFFF' },
});
