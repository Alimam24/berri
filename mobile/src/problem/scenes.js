// Path 2 challenge pictures (PLACEHOLDERS, not final illustrations).
// Rules from the design: soft, faded colours and NO black outlines, so the child's
// black lines always stand out. Every scene is drawn in a 400 × 300 box.
import { Circle, Ellipse, G, Line, Path, Polygon, Rect } from 'react-native-svg';

const C = {
  sky: '#EEF5FB',
  grass: '#DDEFD8',
  grassDark: '#CBE6C4',
  water: '#CFE5F4',
  waterLight: '#E3F0F9',
  tree: '#C6E2BE',
  trunk: '#E6D0B8',
  skin: '#F7DCCB',
  hair: '#E2C2AE',
  blush: '#FBD3E0',
  berry: '#F3A9C1',
  sun: '#FFF1C9',
  stone: '#E6E1EA',
  wall: '#F1DCD2',
  cloud: '#E4EAF1',
  rain: '#BFD9EE',
  roof: '#F6C6D6',
};

function Kid({ x, y, shirt = C.berry, s = 1 }) {
  return (
    <G>
      <Circle cx={x} cy={y} r={12 * s} fill={C.skin} />
      <Path d={`M ${x - 12 * s} ${y - 4 * s} Q ${x} ${y - 20 * s} ${x + 12 * s} ${y - 4 * s}`} fill={C.hair} />
      <Rect x={x - 11 * s} y={y + 13 * s} width={22 * s} height={28 * s} rx={9 * s} fill={shirt} />
      <Rect x={x - 9 * s} y={y + 39 * s} width={7 * s} height={16 * s} rx={3 * s} fill={C.hair} />
      <Rect x={x + 2 * s} y={y + 39 * s} width={7 * s} height={16 * s} rx={3 * s} fill={C.hair} />
    </G>
  );
}

function Sky() {
  return <Rect x="0" y="0" width="400" height="300" fill={C.sky} />;
}

function River() {
  return (
    <G>
      <Sky />
      <Circle cx="340" cy="50" r="24" fill={C.sun} />
      <Rect x="0" y="150" width="140" height="150" fill={C.grass} />
      <Rect x="260" y="150" width="140" height="150" fill={C.grass} />
      <Rect x="140" y="150" width="120" height="150" fill={C.water} />
      {[175, 205, 235, 265].map((y) => (
        <Path key={y} d={`M 150 ${y} q 12 -6 24 0 t 24 0 t 24 0 t 24 0`} stroke={C.waterLight} strokeWidth="4" fill="none" />
      ))}
      <Kid x={80} y={168} />
      <Rect x="300" y="110" width="60" height="46" fill={C.blush} />
      <Polygon points="292,112 330,82 368,112" fill={C.roof} />
      <Circle cx="290" cy="230" r="8" fill={C.berry} />
      <Circle cx="330" cy="250" r="8" fill={C.berry} />
    </G>
  );
}

function Kite() {
  return (
    <G>
      <Sky />
      <Rect x="0" y="220" width="400" height="80" fill={C.grass} />
      <Rect x="275" y="140" width="26" height="90" rx="8" fill={C.trunk} />
      <Circle cx="288" cy="110" r="70" fill={C.tree} />
      <Circle cx="240" cy="130" r="40" fill={C.tree} />
      <Circle cx="335" cy="130" r="42" fill={C.tree} />
      <Polygon points="300,60 322,82 300,112 278,82" fill={C.berry} />
      <Path d="M 300 112 q -10 40 -40 60 q -20 14 -30 40" stroke={C.berry} strokeWidth="2" fill="none" opacity="0.7" />
      <Kid x={90} y={180} shirt={C.water} />
      <Circle cx="140" cy="60" r="20" fill={C.sun} />
    </G>
  );
}

function Garden() {
  return (
    <G>
      <Sky />
      <Rect x="0" y="170" width="400" height="130" fill={C.grass} />
      <Path d="M 90 240 Q 200 200 330 250" stroke={C.trunk} strokeWidth="18" fill="none" opacity="0.6" />
      <Ellipse cx="70" cy="215" rx="40" ry="14" fill={C.stone} />
      <Rect x="30" y="170" width="80" height="45" fill={C.stone} />
      <Rect x="36" y="120" width="6" height="52" fill={C.trunk} />
      <Rect x="98" y="120" width="6" height="52" fill={C.trunk} />
      <Polygon points="24,124 70,96 116,124" fill={C.roof} />
      <Rect x="62" y="150" width="16" height="16" rx="3" fill={C.water} />
      {[300, 330, 360].map((x, i) => (
        <G key={x}>
          <Path d={`M ${x} 255 q 4 -24 -6 -40`} stroke={C.grassDark} strokeWidth="4" fill="none" />
          <Circle cx={x - 8} cy={212 + i * 3} r="9" fill={C.berry} opacity="0.75" />
        </G>
      ))}
      <Circle cx="330" cy="50" r="26" fill={C.sun} />
    </G>
  );
}

function Rain() {
  const drops = [];
  for (let i = 0; i < 26; i += 1) {
    const x = 20 + ((i * 53) % 370);
    const y = 90 + ((i * 37) % 110);
    drops.push(<Line key={i} x1={x} y1={y} x2={x - 4} y2={y + 12} stroke={C.rain} strokeWidth="3" strokeLinecap="round" />);
  }
  return (
    <G>
      <Rect x="0" y="0" width="400" height="300" fill="#EAEFF4" />
      <Rect x="0" y="225" width="400" height="75" fill={C.grass} />
      {[[90, 55], [200, 45], [310, 60]].map(([x, y]) => (
        <G key={x}>
          <Circle cx={x - 30} cy={y + 10} r="24" fill={C.cloud} />
          <Circle cx={x} cy={y} r="32" fill={C.cloud} />
          <Circle cx={x + 32} cy={y + 10} r="24" fill={C.cloud} />
        </G>
      ))}
      {drops}
      <Ellipse cx="200" cy="245" rx="34" ry="18" fill={C.hair} />
      <Circle cx="232" cy="225" r="16" fill={C.hair} />
      <Ellipse cx="242" cy="216" rx="6" ry="10" fill={C.trunk} />
      <Rect x="176" y="255" width="8" height="18" rx="3" fill={C.hair} />
      <Rect x="212" y="255" width="8" height="18" rx="3" fill={C.hair} />
      <Ellipse cx="340" cy="230" rx="38" ry="22" fill={C.tree} />
    </G>
  );
}

function Ball() {
  return (
    <G>
      <Sky />
      <Rect x="0" y="220" width="400" height="80" fill={C.grass} />
      <Rect x="185" y="70" width="40" height="155" fill={C.wall} />
      {[90, 120, 150, 180].map((y) => (
        <Line key={y} x1="185" y1={y} x2="225" y2={y} stroke="#F7E9E2" strokeWidth="3" />
      ))}
      <Kid x={70} y={170} />
      <Kid x={120} y={175} shirt={C.water} />
      <Circle cx="320" cy="238" r="16" fill={C.berry} />
      <Path d="M 306 232 q 14 10 28 0" stroke="#F8C9D8" strokeWidth="3" fill="none" />
      <Circle cx="330" cy="50" r="22" fill={C.sun} />
    </G>
  );
}

function Box() {
  return (
    <G>
      <Sky />
      <Polygon points="0,270 400,120 400,300 0,300" fill={C.grass} />
      <Rect x="330" y="80" width="50" height="45" fill={C.blush} />
      <Polygon points="322,84 355,58 388,84" fill={C.roof} />
      <Rect x="70" y="222" width="50" height="40" rx="4" fill={C.trunk} />
      <Line x1="70" y1="236" x2="120" y2="236" stroke="#EFE0CF" strokeWidth="3" />
      <Kid x={40} y={205} />
      <Kid x={150} y={198} shirt={C.water} />
      <Circle cx="60" cy="50" r="22" fill={C.sun} />
    </G>
  );
}

const SCENES = { river: River, kite: Kite, garden: Garden, rain: Rain, ball: Ball, box: Box };

export default function Scene({ name }) {
  const Comp = SCENES[name] || River;
  return <Comp />;
}
