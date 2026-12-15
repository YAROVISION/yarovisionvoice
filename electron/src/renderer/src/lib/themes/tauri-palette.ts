import { GROVE_THEME, type ThemeColors, type ThemeDefinition } from './t3-palettes';

// YAROVISION voice Classic: a deep slate-teal canvas (#020608 / #0d1418 / #1c252b)
// with soft sage-gray text (#cad2cb) and cool steel-teal actions (#93b4bc / #486b85).
// The light variant is a complementary adaptation; the original default is dark.
function colors(light: boolean): ThemeColors {
  const canvas = light ? '#eef2f0' : '#0d1418';
  const chrome = light ? '#dfe6e3' : '#020608';
  const surface = light ? '#f7f9f8' : '#1c252b';
  const text = light ? '#1c252b' : '#cad2cb';
  const muted = light ? '#435d70' : '#8ca6ae';
  const action = light ? '#486b85' : '#93b4bc';
  const border = light ? 'rgb(28 37 43 / 14%)' : 'rgb(147 180 188 / 16%)';
  const hover = light ? '#d8e2e0' : '#24323c';
  return {
    ...(light ? GROVE_THEME.colors : GROVE_THEME.variants!.dark!),
    canvas,
    chrome,
    toolbar: chrome,
    toolbarForeground: text,
    toolbarBorder: border,
    toolbarControl: surface,
    toolbarControlForeground: text,
    toolbarControlHover: hover,
    surface,
    surfaceRaised: light ? '#ffffff' : '#243139',
    surfaceOverlay: light ? '#f7f9f8' : '#243139',
    text,
    textMuted: muted,
    border,
    input: border,
    focus: action,
    accent: action,
    accentForeground: light ? '#ffffff' : '#020608',
    secondary: hover,
    secondaryForeground: text,
    muted: hover,
    mutedForeground: muted,
    placeholder: muted,
    secondaryLabel: muted,
    iconMuted: muted,
    error: light ? '#9d0006' : '#fb4934',
    errorForeground: light ? '#9d0006' : '#fb4934',
    errorSurface: surface,
    warning: light ? '#af3a03' : '#fabd2f',
    warningForeground: light ? '#af3a03' : '#fabd2f',
    warningSurface: surface,
    update: action,
    updateForeground: action,
    updateSurface: light ? '#d8e2e0' : '#1f3240',
    accentSurface: hover,
    accentSurfaceForeground: text,
    messageSurface: surface,
    messageForeground: text,
    messageAction: action,
    messageActionForeground: light ? '#ffffff' : '#020608',
    messageActionHover: light ? '#3a586e' : '#7fa3ac',
    codeBackground: chrome,
    codeForeground: text,
    sidebar: chrome,
    sidebarForeground: text,
    sidebarMutedForeground: muted,
    sidebarControlSurface: surface,
    sidebarRowHover: hover,
    sidebarRowActive: light ? '#c7d7dc' : '#2b4152',
    sidebarRowSelected: surface,
    sidebarBorder: border,
    terminalBackground: canvas,
    terminalForeground: text,
    terminalCursor: action,
    terminalSelection: light ? '#c7d7dc' : '#2b4152',
    terminalScrollbar: border,
    terminalScrollbarHover: muted,
  };
}
export const TAURI_THEME: ThemeDefinition = {
  id: 'heritage',
  label: 'YAROVISION voice Classic',
  appearance: 'dark',
  colors: colors(false),
  variants: { light: colors(true) },
  sidebarArtwork: true,
};
