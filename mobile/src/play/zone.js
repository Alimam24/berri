// Which part of the app a screen belongs to. <Screen zone="play"> sets it; Button, IconButton
// and others read it, so child screens change without editing every button.
//   'play' = stories, drawing, child home: chunky buttons, sounds, Berri
//   'quiz' = the skill quiz: calm look, neutral tap sound only
//   null   = grown-up screens: exactly as before
import { createContext, useContext } from 'react';

export const ZoneContext = createContext(null);
export const useZone = () => useContext(ZoneContext);
