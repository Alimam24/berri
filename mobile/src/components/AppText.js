import { Text } from 'react-native';
import { colors, type } from '../theme';
import { useLayout } from '../useLayout';

// All text in the app goes through this, so fonts and sizes stay consistent.
// variant: display | title | heading | question | body | button | label | small | caption
export default function AppText({ variant = 'body', color = colors.ink, center, style, children, ...rest }) {
  const { isTablet } = useLayout();
  const base = type[variant] || type.body;
  const grow = isTablet && ['display', 'title', 'heading', 'question', 'body'].includes(variant) ? 1.2 : 1;
  return (
    <Text
      {...rest}
      style={[
        base,
        { color, fontSize: Math.round(base.fontSize * grow), lineHeight: Math.round(base.lineHeight * grow) },
        center && { textAlign: 'center' },
        style,
      ]}
    >
      {children}
    </Text>
  );
}
