import { useWindowDimensions } from 'react-native';

// Phone vs tablet, portrait vs landscape, plus the size values that change with them.
export function useLayout() {
  const { width, height } = useWindowDimensions();
  const isTablet = Math.min(width, height) >= 600;
  const isLandscape = width > height;
  return {
    width,
    height,
    isTablet,
    isLandscape,
    buttonHeight: isTablet ? 64 : 56,
    pagePadding: isTablet ? 32 : 20,
    contentMax: isTablet ? 680 : 520, // reading column is capped so lines stay short
    scale: isTablet ? 1.2 : 1,
  };
}
