import { useState } from 'react';
import { AppText, Button, Dialog } from '../components';
import { colors } from '../theme';

export function DraftStatus({ draft }) {
  if (!draft.status || draft.status === 'saving') return null;
  return (
    <AppText variant="caption" color={colors.inkMuted} accessibilityLiveRegion="polite">
      {draft.status === 'saved' ? 'Draft saved on this device' : 'Could not save your draft on this device.'}
    </AppText>
  );
}

export function DraftExit({ draft, visible, onCancel, onLeave }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const finish = async (discard) => {
    if (busy) return;
    setBusy(true);
    const ok = await (discard ? draft.discard() : draft.save());
    setBusy(false);
    if (ok) {
      setError(null);
      onLeave();
    } else {
      setError(discard ? 'Could not discard your draft. Try again.' : 'Could not save your draft. Try again.');
    }
  };

  return (
    <Dialog visible={visible} title="Leave this activity?"
      message="Save what you wrote so you can finish it later."
      safeLabel="Keep writing" onSafe={() => { if (!busy) { setError(null); onCancel(); } }}>
      <Button title="Save and leave" loading={busy} onPress={() => finish(false)} style={{ marginTop: 16 }} />
      <Button title="Discard draft and leave" variant="text" disabled={busy} onPress={() => finish(true)} />
      {error ? <AppText variant="small" accessibilityLiveRegion="polite">{error}</AppText> : null}
    </Dialog>
  );
}
