// Berri design tokens (Path 1 Story Reader + Path 2 Problem Solving designs).
// One font family for the whole app: Nunito (the logo font). Path 2's design used Poppins;
// its notes say switching is a single type-token change, so Nunito is used everywhere.

export const colors = {
  primary: '#D71853', // Raspberry 500: main buttons, selected tool, progress
  primaryDark: '#A8103F', // Raspberry 700: pressed, done steps, small text on blush
  secondary: '#FFDEE9', // Blush 100: cards, banners, chips
  blush200: '#F9C3D5', // decoration only, never text
  surface: '#FFFFFF',
  surfaceTint: '#FFF4F8', // Blush 50: page backgrounds
  line: '#F4C2D3', // borders, canvas edge
  ink: '#2E1220', // Ink 900: all reading text
  inkMuted: '#6B4A5A', // Ink 600: secondary text
  ink400: '#9C7486', // input borders, upcoming steps (not text)
  disabled: '#C59AAB',
  gold: '#E8A416',
  starEmpty: '#D8D5DA',
  completedTint: '#DBF3EA',
  completedBorder: '#9CCFBB',
  completedDark: '#205E49',
  scrim: 'rgba(46,18,32,0.5)',
  sun: '#FFC02E',
  leaf: '#6BB77B',
  leafDark: '#3F8A52',
  drawingInk: '#000000', // the child's strokes only, never UI
};

export const fonts = {
  regular: 'Nunito_400Regular',
  bold: 'Nunito_800ExtraBold',
  black: 'Nunito_900Black',
};

export const space = { xs: 4, s: 8, m: 12, l: 16, xl: 24, xxl: 32, xxxl: 48 };

export const radius = { chip: 999, button: 999, tool: 18, card: 22, dialog: 28 };

// Sizes for phone; tablet values come from useLayout().
export const type = {
  display: { fontFamily: fonts.bold, fontSize: 30, lineHeight: 36 },
  title: { fontFamily: fonts.bold, fontSize: 26, lineHeight: 32 },
  heading: { fontFamily: fonts.bold, fontSize: 24, lineHeight: 30 },
  question: { fontFamily: fonts.bold, fontSize: 20, lineHeight: 28 },
  body: { fontFamily: fonts.regular, fontSize: 20, lineHeight: 32 },
  button: { fontFamily: fonts.bold, fontSize: 20, lineHeight: 24 },
  label: { fontFamily: fonts.bold, fontSize: 18, lineHeight: 26 },
  small: { fontFamily: fonts.regular, fontSize: 16, lineHeight: 24 },
  caption: { fontFamily: fonts.bold, fontSize: 15, lineHeight: 20 },
};

export const TOUCH_MIN = 48;
