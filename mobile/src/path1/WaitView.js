// Berri thinking while an answer is being read. The same for every child.
import { View } from 'react-native';
import { AppText } from '../components';
import Berri from '../play/Berri';
import { PulsingDots } from '../problem/FlowParts';
import { colors } from '../theme';

export default function WaitView({ title, line, mood = 'think', dots = true, children }) {
  return (
    <>
      <View style={{ flex: 1, justifyContent: 'center', alignItems: 'center', paddingVertical: 24 }} accessibilityLiveRegion="polite">
        <Berri mood={mood} size={150} />
        <AppText variant="title" center style={{ marginTop: 16 }}>{title}</AppText>
        {line ? <AppText variant="body" color={colors.inkMuted} center style={{ marginTop: 6 }}>{line}</AppText> : null}
        {dots ? <PulsingDots /> : null}
      </View>
      {children ? <View style={{ gap: 10, paddingBottom: 16 }}>{children}</View> : null}
    </>
  );
}
