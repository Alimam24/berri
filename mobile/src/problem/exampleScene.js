// A practice picture for the Problem Solvers intro only. It is not one of the five challenges,
// so showing a solution on it gives nothing away. Drawn in a 400 × 300 box.
import { Circle, G, Path, Polygon, Rect } from 'react-native-svg';

export default function ExampleScene() {
  return (
    <G>
      <Rect x="0" y="0" width="400" height="300" fill="#BBDDF9" />
      <Circle cx="60" cy="48" r="22" fill="#FBCB3F" />
      <Rect x="0" y="212" width="400" height="88" fill="#8DC05F" />
      <Rect x="284" y="130" width="26" height="92" fill="#8B5320" />
      <Circle cx="297" cy="92" r="62" fill="#5E9E48" />
      <Circle cx="250" cy="112" r="38" fill="#5E9E48" />
      <Circle cx="344" cy="112" r="38" fill="#5E9E48" />
      <Path d="M 300 104 q -8 22 -24 26" stroke="#A8103F" strokeWidth="3" strokeLinecap="round" fill="none" />
      <Polygon points="300,44 324,72 300,104 276,72" fill="#F5B52E" />
      <Polygon points="300,44 324,72 276,72" fill="#DF3527" />
      <Circle cx="110" cy="148" r="19" fill="#F9C9A2" />
      <Path d="M 91 146 A 19 19 0 0 1 129 146 Z" fill="#4A2C17" />
      <Rect x="94" y="168" width="32" height="34" rx="9" fill="#F07C2B" />
      <Rect x="96" y="200" width="12" height="28" fill="#1C5694" />
      <Rect x="112" y="200" width="12" height="28" fill="#1C5694" />
    </G>
  );
}
