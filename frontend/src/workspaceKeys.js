export function handleWorkspaceKey(event, step, setZoom, reset) {
  if (event.defaultPrevented || event.altKey || event.metaKey || event.ctrlKey ||
      event.target.closest?.('input, select, textarea, [contenteditable], [role="dialog"], .inference-settings')) return
  if (['+', '=', '-', '0'].includes(event.key)) {
    event.preventDefault()
    if (event.key === '0') reset()
    else setZoom(event.key === '-' ? 1 / 1.1 : 1.1)
  } else if (['ArrowUp', 'ArrowRight', 'ArrowDown', 'ArrowLeft'].includes(event.key)) {
    event.preventDefault()
    step(['ArrowUp', 'ArrowRight'].includes(event.key) ? 1 : -1)
  }
}
