// Clipboard copy with a fallback for non-secure contexts.
//
// navigator.clipboard only exists on secure origins (HTTPS or
// localhost). taskd is typically served over plain HTTP on a LAN IP,
// where the API is undefined and writeText throws - so we fall back to
// the legacy execCommand path, which is not gated on a secure context.

export async function copyTextToClipboard(text) {
  if (navigator.clipboard && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(text)
      return true
    } catch (err) {
      // Permission denied or similar - try the legacy path
    }
  }

  const textarea = document.createElement('textarea')
  textarea.value = text
  // Off-screen but focusable: display:none breaks execCommand('copy')
  // in some browsers
  textarea.style.position = 'fixed'
  textarea.style.top = '0'
  textarea.style.left = '0'
  textarea.style.opacity = '0'
  textarea.setAttribute('readonly', '')
  document.body.appendChild(textarea)

  // Preserve the current selection so the page does not jump
  const selection = document.getSelection()
  const previousRange =
    selection && selection.rangeCount > 0 ? selection.getRangeAt(0) : null

  textarea.focus()
  textarea.select()
  textarea.setSelectionRange(0, text.length)

  let ok = false
  try {
    ok = document.execCommand('copy')
  } catch (err) {
    ok = false
  }

  document.body.removeChild(textarea)
  if (previousRange && selection) {
    selection.removeAllRanges()
    selection.addRange(previousRange)
  }
  return ok
}
