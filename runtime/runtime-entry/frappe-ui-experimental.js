// `frappe-ui/experimental` is a separate export subpath, so it needs its own asset.
// Only the CommandPalette family, named one by one. The whole subpath also holds the
// parked v0 TextEditor (TipTap), v1 Charts, ListView, Calendar, ThemeSwitcher and the
// sprite icons, and frappe-ui marks every .vue file as a side effect, so `export *`
// would pull all of them into this asset. Named exports keep it to the seven parts,
// which reuse the Dialog and Button chunks the frappe-ui barrel already loads.
export {
  CommandPalette,
  CommandPaletteInput,
  CommandPaletteList,
  CommandPaletteGroup,
  CommandPaletteItem,
  CommandPaletteEmpty,
  CommandPaletteFooter,
} from 'frappe-ui/experimental'
