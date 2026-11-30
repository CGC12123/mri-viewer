// Precomputed 256-entry RGB lookup tables (zero per-frame allocations)

function clamp01(v) {
  return v < 0 ? 0 : v > 1 ? 1 : v
}

function interpStops(stops, t) {
  const x = clamp01(t) * (stops.length - 1)
  const i = Math.min(stops.length - 2, Math.floor(x))
  const f = x - i
  const a = stops[i]
  const b = stops[i + 1]
  return [
    Math.round(a[0] + (b[0] - a[0]) * f),
    Math.round(a[1] + (b[1] - a[1]) * f),
    Math.round(a[2] + (b[2] - a[2]) * f),
  ]
}

const TURBO_STOPS = [
  [48, 18, 59],
  [65, 69, 171],
  [70, 122, 239],
  [54, 172, 249],
  [27, 214, 212],
  [44, 240, 155],
  [112, 254, 96],
  [183, 247, 53],
  [235, 213, 57],
  [254, 165, 49],
  [248, 108, 25],
  [222, 60, 11],
  [177, 25, 3],
  [122, 4, 3],
]

const VIRIDIS_STOPS = [
  [68, 1, 84],
  [72, 35, 116],
  [64, 67, 135],
  [52, 94, 141],
  [41, 120, 142],
  [32, 144, 140],
  [34, 167, 132],
  [68, 190, 112],
  [121, 209, 81],
  [189, 222, 38],
  [253, 231, 37],
]

const INFERNO_STOPS = [
  [0, 0, 4],
  [27, 12, 65],
  [74, 12, 107],
  [120, 28, 109],
  [165, 44, 96],
  [207, 68, 70],
  [237, 105, 37],
  [251, 155, 6],
  [247, 209, 61],
  [252, 255, 164],
]

function sampleColor(name, t) {
  const x = clamp01(t)
  if (name === 'gray') {
    const v = Math.round(x * 255)
    return [v, v, v]
  }
  if (name === 'turbo') return interpStops(TURBO_STOPS, x)
  if (name === 'viridis') return interpStops(VIRIDIS_STOPS, x)
  if (name === 'inferno') return interpStops(INFERNO_STOPS, x)
  if (name === 'jet') {
    return [
      Math.round(clamp01(1.5 - Math.abs(4 * x - 3)) * 255),
      Math.round(clamp01(1.5 - Math.abs(4 * x - 2)) * 255),
      Math.round(clamp01(1.5 - Math.abs(4 * x - 1)) * 255),
    ]
  }
  if (x < 0.5) {
    const k = x * 2
    return [Math.round(29 + (255 - 29) * k), Math.round(78 + (255 - 78) * k), Math.round(216 + (255 - 216) * k)]
  }
  const k = (x - 0.5) * 2
  return [Math.round(255 + (220 - 255) * k), Math.round(255 - (255 - 38) * k), Math.round(255 - (255 - 38) * k)]
}

function buildLut(name) {
  const lut = new Uint8Array(256 * 3)
  for (let i = 0; i < 256; i++) {
    const [r, g, b] = sampleColor(name, i / 255)
    lut[i * 3] = r
    lut[i * 3 + 1] = g
    lut[i * 3 + 2] = b
  }
  return lut
}

function buildPreview(name, direction = '90deg') {
  const stops = []
  for (let i = 0; i <= 16; i++) {
    const [r, g, b] = sampleColor(name, i / 16)
    stops.push(`rgb(${r},${g},${b}) ${(i / 16 * 100).toFixed(1)}%`)
  }
  return `linear-gradient(${direction}, ${stops.join(',')})`
}

export const COLORMAPS = [
  { value: 'gray', label: '灰度', preview: buildPreview('gray') },
  { value: 'jet', label: 'Jet', preview: buildPreview('jet') },
  { value: 'turbo', label: 'Turbo', preview: buildPreview('turbo') },
  { value: 'viridis', label: 'Viridis', preview: buildPreview('viridis') },
  { value: 'inferno', label: 'Inferno', preview: buildPreview('inferno') },
  { value: 'diverging', label: '蓝白红', preview: buildPreview('diverging') },
]

const LUT_CACHE = new Map()
for (const entry of COLORMAPS) LUT_CACHE.set(entry.value, buildLut(entry.value))

export function getLut(name) {
  return LUT_CACHE.get(name) || LUT_CACHE.get('gray')
}

export function buildColorbarGradient(name, zeroBlack = false) {
  if (zeroBlack && name !== 'gray') {
    const stops = ['rgb(0,0,0) 0%']
    const [r0, g0, b0] = sampleColor(name, 0)
    stops.push(`rgb(${r0},${g0},${b0}) 4%`)
    for (let i = 1; i <= 16; i++) {
      const [r, g, b] = sampleColor(name, i / 16)
      stops.push(`rgb(${r},${g},${b}) ${(4 + (i / 16) * 96).toFixed(1)}%`)
    }
    return { background: `linear-gradient(to top, ${stops.join(',')})` }
  }
  return { background: buildPreview(name, 'to top') }
}

const QUANT_PREFIXES = ['CBV', 'CBF', 'RCBV', 'RCBF', 'MTT', 'TTP', 'TMAX', 'KTRANS']

export function isQuantitativeModality(name) {
  if (!name) return false
  const upper = String(name).toUpperCase()
  return QUANT_PREFIXES.some(prefix => upper === prefix || upper.startsWith(`${prefix}_`) || upper.startsWith(`SYN_${prefix}`))
}

export function defaultMapForModality(name) {
  return isQuantitativeModality(name) ? 'jet' : 'gray'
}

export const MASK_COLORS = [
  { key: 'emerald', label: '翠绿', rgb: [16, 185, 129], hex: '#10b981' },
  { key: 'rose', label: '玫红', rgb: [244, 63, 94], hex: '#f43f5e' },
  { key: 'amber', label: '琥珀', rgb: [245, 158, 11], hex: '#f59e0b' },
  { key: 'sky', label: '天蓝', rgb: [56, 189, 248], hex: '#38bdf8' },
  { key: 'violet', label: '紫罗兰', rgb: [192, 132, 252], hex: '#c084fc' },
]

export const MULTI_LABEL_PALETTE = [
  [16, 185, 129],
  [244, 63, 94],
  [56, 189, 248],
  [245, 158, 11],
  [192, 132, 252],
  [251, 146, 60],
]
