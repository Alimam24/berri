// Turns sound effects and vibration on or off. A music note, so it is never confused
// with the speaker icon that means "read this to me".
import { Pressable } from 'react-native';
import { MaterialCommunityIcons } from '@expo/vector-icons';
import { colors } from '../theme';
import { play, useSounds } from './sound';

export default function SoundButton() {
  const [on, setOn] = useSounds();
  return (
    <Pressable
      onPress={() => {
        setOn(!on);
        if (!on) play('pop'); // heard only when turning sounds on
      }}
      accessibilityRole="switch"
      accessibilityLabel="Sounds"
      accessibilityState={{ checked: on }}
      hitSlop={6}
      style={({ pressed }) => ({
        width: 48, height: 48, borderRadius: 24, alignItems: 'center', justifyContent: 'center',
        backgroundColor: pressed ? colors.secondary : colors.surface,
      })}
    >
      <MaterialCommunityIcons name={on ? 'music-note' : 'music-note-off'} size={26} color={colors.primaryDark} />
    </Pressable>
  );
}
