export const fontScales = [
  { key: 'compact', label: '紧凑', size: 12 },
  { key: 'standard', label: '标准', size: 13 },
  { key: 'comfortable', label: '舒适', size: 14.5 },
  { key: 'large', label: '大号', size: 16 },
]

const storageKey = 'mri_viewer_font_scale'

export function applyFontScale(key = localStorage.getItem(storageKey)) {
  const scale = fontScales.find(option => option.key === key)?.key ?? 'standard'
  document.documentElement.dataset.fontScale = scale
  if (key === scale) localStorage.setItem(storageKey, scale)
}
