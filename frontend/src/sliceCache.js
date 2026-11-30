const MAX_ENTRIES = 220
const cache = new Map()
const inFlight = new Map()

function touch(key, entry) {
  cache.delete(key)
  cache.set(key, entry)
  while (cache.size > MAX_ENTRIES) {
    const oldest = cache.keys().next().value
    cache.delete(oldest)
  }
}

async function performFetch(url, signal) {
  const response = await fetch(url, { signal })
  if (response.status === 401) {
    window.dispatchEvent(new Event('viewer-auth-expired'))
    throw new Error('登录状态已失效，请重新登录')
  }
  if (!response.ok) {
    let detail = '读取影像失败'
    try {
      const body = await response.json()
      if (typeof body?.detail === 'string') detail = body.detail
    } catch {}
    throw new Error(detail)
  }
  const buffer = await response.arrayBuffer()
  const width = Number(response.headers.get('X-Width'))
  const height = Number(response.headers.get('X-Height'))
  const values = new Float32Array(buffer)
  if (!width || !height || values.length !== width * height) {
    throw new Error('切片数据尺寸无效')
  }
  const windowMin = Number(response.headers.get('X-Window-Min'))
  const windowMax = Number(response.headers.get('X-Window-Max'))
  const dataMinHeader = response.headers.get('X-Data-Min')
  const dataMaxHeader = response.headers.get('X-Data-Max')
  const entry = {
    values,
    width,
    height,
    windowMin: Number.isFinite(windowMin) ? windowMin : 0,
    windowMax: Number.isFinite(windowMax) ? windowMax : 1,
    dataMin: dataMinHeader !== null && Number.isFinite(Number(dataMinHeader)) ? Number(dataMinHeader) : windowMin,
    dataMax: dataMaxHeader !== null && Number.isFinite(Number(dataMaxHeader)) ? Number(dataMaxHeader) : windowMax,
  }
  touch(url, entry)
  return entry
}

export async function fetchSlice(url, { signal, bypassCache = false } = {}) {
  if (!bypassCache && cache.has(url)) {
    const cached = cache.get(url)
    touch(url, cached)
    return cached
  }
  if (!bypassCache && inFlight.has(url)) {
    return inFlight.get(url)
  }
  const promise = performFetch(url, signal).finally(() => {
    inFlight.delete(url)
  })
  if (!signal) {
    inFlight.set(url, promise)
  }
  return promise
}

export function fetchSharedSlice(url) {
  if (cache.has(url)) {
    const cached = cache.get(url)
    touch(url, cached)
    return Promise.resolve(cached)
  }
  if (inFlight.has(url)) return inFlight.get(url)
  const promise = performFetch(url, undefined).finally(() => {
    inFlight.delete(url)
  })
  inFlight.set(url, promise)
  return promise
}

export function prefetchSlice(url) {
  if (cache.has(url) || inFlight.has(url)) return
  const promise = performFetch(url, undefined).catch(() => null).finally(() => {
    inFlight.delete(url)
  })
  inFlight.set(url, promise)
}

export function clearSliceCache() {
  cache.clear()
  inFlight.clear()
}
