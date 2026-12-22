import { useCallback, useRef, useState } from 'react';
import { AppState, Platform, View } from 'react-native';
import { useFocusEffect } from 'expo-router';
import { AudioModule, RecordingPresets, createAudioPlayer, setAudioModeAsync, useAudioRecorder } from 'expo-audio';
import { File, Paths } from 'expo-file-system';
import { fetch as expoFetch } from 'expo/fetch';
import { api } from '../api';
import { AppText, Button } from '../components';
import { colors } from '../theme';

const recordingOptions = {
  ...RecordingPresets.HIGH_QUALITY, numberOfChannels: 1, bitRate: 64000,
  web: { mimeType: 'audio/webm', bitsPerSecond: 64000 },
};
const web = Platform.OS === 'web';
const maxBytes = 1024 * 1024;

function removeFile(uri) {
  if (!uri) return;
  if (web) {
    URL.revokeObjectURL(uri);
  } else {
    const file = new File(uri);
    if (file.exists) file.delete();
  }
}

export default function ActivityAudio({ child, activity, onTranscript, onBusy }) {
  const recorder = useAudioRecorder(recordingOptions);
  const [state, setState] = useState(null);
  const [error, setError] = useState(null);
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
    if (active.current === job) {
      active.current = null;
      onBusy?.(false);
      setState(null);
    }
  };

  async function stopRecording(job) {
    if (job.stopping) return job.stopping;
    job.stopping = (async () => {
      try {
        await recorder.stop();
      } finally {
        job.uri = recorder.uri;
        await setAudioModeAsync({ allowsRecording: false });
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
      stopRecording(job).catch(() => {}).finally(() => removeFile(job.uri));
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

  function begin(mode) {
    if (active.current) return null;
    stopPlayback();
    const job = { controller: new AbortController(), recording: false };
    active.current = job;
    onBusy?.(true);
    setError(null);
    setState(mode);
    return job;
  }

  const listen = async (part) => {
    const job = begin('buffering');
    if (!job) return;
    let uri;
    try {
      const wav = await api.listen(child, activity, part, { signal: job.controller.signal, fetcher: expoFetch });
      if (active.current !== job) return;
      if (web) {
        uri = URL.createObjectURL(new Blob([wav], { type: 'audio/wav' }));
      } else {
        const file = new File(Paths.cache, 'berri-prompt-' + Date.now() + '.wav');
        uri = file.uri;
        file.create();
        await file.write(new Uint8Array(wav));
      }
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
        setError(e.message || 'Could not play the audio.');
        end(job);
      }
    } finally {
      removeFile(uri);
    }
  };

  const transcribe = async (job) => {
    if (!job || active.current !== job || job.stopping) return;
    clearTimeout(job.timer);
    setState('transcribing');
    try {
      await stopRecording(job);
      if (active.current !== job) return;
      const body = web ? await (await fetch(job.uri)).blob() : new File(job.uri);
      if (!body.size || body.size > maxBytes) throw new Error('Record up to 60 seconds and 1 MiB.');
      const bytes = new Uint8Array(await body.arrayBuffer());
      if (active.current !== job) return;
      const result = await api.transcribe(child, activity, bytes, web ? 'audio/webm' : 'audio/mp4', {
        signal: job.controller.signal, fetcher: expoFetch,
      });
      if (active.current === job) onTranscript(result.text.slice(0, 1000));
    } catch (e) {
      if (active.current === job) setError(e.message || 'Please record again.');
    } finally {
      removeFile(job.uri);
      end(job);
    }
  };

  const start = async () => {
    const job = begin('preparing');
    if (!job) return;
    try {
      const permission = await AudioModule.requestRecordingPermissionsAsync();
      if (active.current !== job) return;
      if (!permission.granted) throw new Error('Allow microphone access to record an answer.');
      await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
      if (active.current !== job) {
        await setAudioModeAsync({ allowsRecording: false });
        return;
      }
      await recorder.prepareToRecordAsync();
      job.recording = true;
      if (active.current !== job) {
        await stopRecording(job);
        removeFile(job.uri);
        return;
      }
      recorder.record();
      setState('recording');
      job.timer = setTimeout(() => transcribe(job), 59000);
    } catch (e) {
      if (active.current === job) {
        cancel();
        setError(e.message || 'Could not start the microphone.');
      }
    }
  };

  return (
    <View style={{ gap: 6 }}>
      {!state ? (
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
          <Button title="Listen to story" variant="text" icon="volume-2" onPress={() => listen('story')} />
          <Button title="Listen to question" variant="text" icon="volume-2" onPress={() => listen('question')} />
          {onTranscript ? <Button title="Record answer" variant="text" icon="mic" onPress={start} /> : null}
        </View>
      ) : null}
      {state === 'recording' ? <Button title="Stop and transcribe" variant="secondary" onPress={() => transcribe(active.current)} /> : null}
      {state === 'transcribing' ? <AppText variant="small">Transcribing your answer…</AppText> : null}
      {state ? <Button title={state === 'playing' ? 'Stop playback' : 'Cancel audio'} variant="text" onPress={cancel} /> : null}
      {error ? <AppText variant="small" color={colors.primaryDark}>{error}</AppText> : null}
    </View>
  );
}
