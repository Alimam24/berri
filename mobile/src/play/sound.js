// Short sound effects and small vibrations. One place, so "Sounds off" silences everything.
// Missing or broken audio must never stop the app, so every call is wrapped.
import { useEffect, useState } from 'react';
import { createAudioPlayer, setAudioModeAsync } from 'expo-audio';
import * as Haptics from 'expo-haptics';
import { prefs } from '../storage';

const FILES = {
  tap: require('../../assets/sounds/tap.wav'),
  pop: require('../../assets/sounds/pop.wav'),
  whoosh: require('../../assets/sounds/whoosh.wav'),
  pen: require('../../assets/sounds/pen.wav'),
  erase: require('../../assets/sounds/erase.wav'),
  hello: require('../../assets/sounds/hello.wav'),
  onward: require('../../assets/sounds/onward.wav'),
  sticker: require('../../assets/sounds/sticker.wav'),
  celebrate: require('../../assets/sounds/celebrate.wav'),
};
const VOLUME = { tap: 0.35, pop: 0.4, whoosh: 0.4, pen: 0.1, erase: 0.3, hello: 0.5, onward: 0.5, sticker: 0.55, celebrate: 0.6 };

const players = {};
const listeners = new Set();
let on = true;
let voiceOwner = null; // Berri is reading aloud, or the child is recording
let effectGeneration = 0;

function player(name) {
  if (!players[name]) {
    players[name] = createAudioPlayer(FILES[name]);
    players[name].volume = VOLUME[name];
  }
  return players[name];
}

// Call once from app/_layout.js.
export async function initSounds() {
  on = await prefs.sounds();
  listeners.forEach((fn) => fn(on));
  await audioMode('effects').catch(() => {});
}

// How the phone treats our audio. Always send every value: iOS resets the ones left out.
//   'effects' = a phone on silent stays silent
//   'listen'  = the child asked to hear it, so it plays on silent too
//   'record'  = the microphone is on
export function audioMode(kind) {
  return setAudioModeAsync({
    allowsRecording: kind === 'record',
    playsInSilentMode: kind !== 'effects',
    interruptionMode: 'mixWithOthers',
  });
}

export async function play(name) {
  if (!on || voiceOwner) return; // never talk over a voice
  const generation = effectGeneration;
  try {
    const p = player(name);
    await p.seekTo(0);
    if (generation === effectGeneration && on && !voiceOwner) p.play();
  } catch (e) {}
}

// The sound under the child's finger: 'pen' while drawing, 'erase' while rubbing out.
// It follows the hand: louder when the line is fast, silent when the finger rests.
let stroke = null; // { name, level, time, timer }
const REST_MS = 90; // no movement for this long = the finger is resting
const FAST = 0.6; // picture units per millisecond that give full volume

function strokeLevel(level) {
  if (!stroke) return;
  stroke.level = level;
  try {
    player(stroke.name).volume = VOLUME[stroke.name] * level;
  } catch (e) {}
}

export function strokeStart(name) {
  strokeStop();
  if (!on || voiceOwner) return;
  stroke = { name, level: 0, time: Date.now(), timer: null };
  try {
    const p = player(name);
    p.loop = true;
    strokeLevel(0.3); // a small touch, so a dot is heard too
    p.play();
    stroke.timer = setTimeout(() => strokeLevel(0), REST_MS);
  } catch (e) {}
}

// distance: how far the finger moved since the last call, in picture units
export function strokeMove(distance) {
  if (!stroke) return;
  const now = Date.now();
  const speed = distance / Math.max(8, now - stroke.time);
  stroke.time = now;
  const wanted = 0.3 + 0.7 * Math.min(1, speed / FAST);
  const next = stroke.level + (wanted - stroke.level) * 0.5; // smooth, no jumps
  if (Math.abs(next - stroke.level) > 0.04) strokeLevel(next);
  clearTimeout(stroke.timer);
  stroke.timer = setTimeout(() => strokeLevel(0), REST_MS);
}

export function strokeStop() {
  if (!stroke) return;
  clearTimeout(stroke.timer);
  try {
    player(stroke.name).pause();
  } catch (e) {}
  stroke = null;
}

function stopEffects() {
  effectGeneration += 1;
  strokeStop();
  for (const effect of Object.values(players)) {
    try { effect.pause(); } catch (e) {}
  }
}

export function beginVoice(owner) {
  voiceOwner = owner;
  stopEffects();
}

export async function endVoice(owner) {
  if (voiceOwner !== owner) return;
  await audioMode('effects').catch(() => {});
  if (voiceOwner === owner) voiceOwner = null;
}

// kind: 'light' (press) | 'select' (choose a tool, toggle) | 'success' (finished something)
export function buzz(kind = 'light') {
  if (!on || voiceOwner) return; // the microphone would hear it
  const done =
    kind === 'success'
      ? Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success)
      : kind === 'select'
      ? Haptics.selectionAsync()
      : Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light);
  done.catch(() => {});
}

export function setSounds(value) {
  on = !!value;
  if (!on) stopEffects();
  prefs.setSounds(on);
  listeners.forEach((fn) => fn(on));
}

export function useSounds() {
  const [value, setValue] = useState(on);
  useEffect(() => {
    listeners.add(setValue);
    setValue(on);
    return () => listeners.delete(setValue);
  }, []);
  return [value, setSounds];
}
