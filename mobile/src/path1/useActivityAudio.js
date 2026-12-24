// Listen and Record for one quiz question or one story. Everything goes through Central.
// Only one voice at a time, and the voice stops when the question changes or the screen closes.
// The recording is deleted from the device after it is sent, cancelled or failed.
import { useCallback, useEffect, useRef, useState } from 'react';
import { AppState, Platform } from 'react-native';
import { useFocusEffect } from 'expo-router';
import { AudioModule, RecordingPresets, createAudioPlayer, useAudioRecorder } from 'expo-audio';
import { File, Paths } from 'expo-file-system';
import { fetch as expoFetch } from 'expo/fetch';
import { api } from '../api';
import { audioMode, beginVoice, endVoice } from '../play/sound';

const recordingOptions = {
  ...RecordingPresets.HIGH_QUALITY, numberOfChannels: 1, bitRate: 64000,
  web: { mimeType: 'audio/webm', bitsPerSecond: 64000 },
};
const web = Platform.OS === 'web';
const maxBytes = 1024 * 1024;
const MIC = ['preparing', 'recording', 'transcribing'];

function removeFile(uri) {
  if (!uri) return;
  try {
    if (web) {
      URL.revokeObjectURL(uri);
    } else {
      const file = new File(uri);
      if (file.exists) file.delete();
    }
  } catch (e) {}
}

const problem = (kind, message) => Object.assign(new Error(message || kind), { kind });

// state: null | buffering | playing | preparing | recording | transcribing
// part: which text is being read, 'story' or 'question'
// error: null | listen | silent | denied | failed
export function useActivityAudio({ child, activity, onTranscript, enabled = true }) {
  const recorder = useAudioRecorder(recordingOptions);
  const [state, setState] = useState(null);
  const [part, setPart] = useState(null);
  const [error, setError] = useState(null);
  const [seconds, setSeconds] = useState(0);
  const active = useRef(null);
  const playback = useRef(null);

  function stopPlayback() {
    if (!playback.current) return;
    const { player, listener, uri } = playback.current;
    playback.current = null;
    listener?.remove();
    player.release();
    removeFile(uri);
  }

  const end = (job) => {
    clearTimeout(job.timer);
    clearInterval(job.clock);
    if (active.current === job) {
      active.current = null;
      setState(null);
      setPart(null);
      if (!job.recording || job.stopped) endVoice(job);
    }
  };

  async function stopRecording(job) {
    if (job.stopping) return job.stopping;
    job.stopping = (async () => {
      try {
        await recorder.stop();
      } finally {
        job.uri = recorder.uri;
        job.stopped = true;
      }
    })();
    return job.stopping;
  }

  function cancel() {
    stopPlayback();
    const job = active.current;
    if (!job) return;
    job.controller.abort();
    end(job);
    if (job.recording) {
      stopRecording(job).catch(() => {}).finally(() => {
        removeFile(job.uri);
        endVoice(job);
      });
    }
  }

  useFocusEffect(useCallback(() => {
    const subscription = AppState.addEventListener('change', (status) => {
      if (status !== 'active') cancel();
    });
    return () => {
      subscription.remove();
      cancel();
    };
  }, [recorder]));

  // Another question, or the answer is on its way: stop whatever is running.
  const key = JSON.stringify(activity);
  useEffect(() => {
    if (!enabled) cancel();
    return () => {
      cancel();
      setError(null);
    };
  }, [key, enabled]);

  function begin(mode) {
    if (active.current && MIC.includes(active.current.mode)) return null;
    cancel(); // another voice may be reading
    const job = { mode, controller: new AbortController(), recording: false };
    active.current = job;
    beginVoice(job);
    setError(null);
    setState(mode);
    return job;
  }

  const listen = async (which) => {
    if (active.current && !MIC.includes(active.current.mode) && active.current.part === which) {
      cancel(); // the same button stops it
      return;
    }
    const job = begin('buffering');
    if (!job) return;
    job.part = which;
    setPart(which);
    let uri;
    try {
      const wav = await api.listen(child, activity, which, { signal: job.controller.signal, fetcher: expoFetch });
      if (active.current !== job) return;
      if (web) {
        uri = URL.createObjectURL(new Blob([wav], { type: 'audio/wav' }));
      } else {
        const file = new File(Paths.cache, 'berri-prompt-' + Date.now() + '.wav');
        uri = file.uri;
        file.create();
        await file.write(new Uint8Array(wav));
      }
      await audioMode('listen');
      if (active.current !== job) return;
      const player = createAudioPlayer({ uri });
      const listener = player.addListener('playbackStatusUpdate', (status) => {
        if (status.didJustFinish && playback.current?.player === player) {
          stopPlayback();
          end(job);
        }
      });
      playback.current = { player, listener, uri };
      uri = null;
      player.play();
      setState('playing');
    } catch (e) {
      if (active.current === job) {
        stopPlayback();
        setError('listen');
        end(job);
      }
    } finally {
      removeFile(uri);
    }
  };

  const transcribe = async (job) => {
    if (!job || active.current !== job || job.stopping) return;
    clearTimeout(job.timer);
    clearInterval(job.clock);
    job.mode = 'transcribing';
    setState('transcribing');
    try {
      await stopRecording(job);
      if (active.current !== job) return;
      const body = web ? await (await fetch(job.uri)).blob() : new File(job.uri);
      if (!body.size) throw problem('silent');
      if (body.size > maxBytes) throw problem('failed');
      const bytes = new Uint8Array(await body.arrayBuffer());
      if (active.current !== job) return;
      const result = await api.transcribe(child, activity, bytes, web ? 'audio/webm' : 'audio/mp4', {
        signal: job.controller.signal, fetcher: expoFetch,
      });
      if (active.current !== job) return;
      const words = result.text.trim();
      if (!words) throw problem('silent');
      onTranscript(words);
    } catch (e) {
      const silent = e.kind === 'silent' || [e.code, e.details?.path_error_code].includes('NO_SPEECH');
      if (active.current === job) setError(silent ? 'silent' : 'failed');
    } finally {
      removeFile(job.uri);
      end(job);
    }
  };

  const record = async () => {
    const job = begin('preparing');
    if (!job) return;
    try {
      const permission = await AudioModule.requestRecordingPermissionsAsync();
      if (active.current !== job) return;
      if (!permission.granted) throw problem('denied');
      await audioMode('record');
      if (active.current !== job) {
        endVoice(job);
        return;
      }
      await recorder.prepareToRecordAsync();
      job.recording = true;
      if (active.current !== job) {
        await stopRecording(job);
        removeFile(job.uri);
        endVoice(job);
        return;
      }
      recorder.record();
      job.mode = 'recording';
      setSeconds(0);
      setState('recording');
      job.clock = setInterval(() => setSeconds((s) => s + 1), 1000);
      job.timer = setTimeout(() => transcribe(job), 59000);
    } catch (e) {
      if (active.current === job) {
        cancel();
        setError(e.kind === 'denied' ? 'denied' : 'failed');
      }
    }
  };

  return {
    state, part, error, seconds, listen, record, cancel,
    finish: () => transcribe(active.current),
    micBusy: MIC.includes(state), // the answer cannot be sent while the child is speaking
  };
}
