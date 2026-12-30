/**
 * Saving an AI-made image: the downloaded copy carries a small visible label.
 * If the canvas step fails, the original is saved under a file name that still
 * says it is AI-generated.
 */

export function aiImageFileName(base: string, ext: string): string {
  return `${base}-ai-generated.${ext}`
}

/** Where the label goes (bottom-left), scaled to the image so it stays readable. */
export function labelLayout(width: number, height: number) {
  const fontSize = Math.max(12, Math.round(Math.min(width, height) * 0.03))
  const padding = Math.round(fontSize * 0.5)
  const margin = fontSize
  return { fontSize, padding, x: margin, y: height - margin - fontSize - padding * 2, height: fontSize + padding * 2 }
}

function renderLabelled(src: string, mime: string, label: string): Promise<Blob> {
  return new Promise((resolve, reject) => {
    const img = new Image()
    img.onload = () => {
      try {
        const canvas = document.createElement('canvas')
        canvas.width = img.naturalWidth
        canvas.height = img.naturalHeight
        const ctx = canvas.getContext('2d')
        if (!ctx || !canvas.width || !canvas.height) throw new Error('canvas unavailable')
        ctx.drawImage(img, 0, 0)
        const box = labelLayout(canvas.width, canvas.height)
        ctx.font = `600 ${box.fontSize}px sans-serif`
        ctx.fillStyle = 'rgba(0,0,0,0.6)'
        ctx.fillRect(box.x, box.y, ctx.measureText(label).width + box.padding * 2, box.height)
        ctx.fillStyle = '#fff'
        ctx.textBaseline = 'middle'
        ctx.fillText(label, box.x + box.padding, box.y + box.height / 2)
        canvas.toBlob(blob => (blob ? resolve(blob) : reject(new Error('empty canvas'))), mime)
      } catch (err) {
        reject(err)
      }
    }
    img.onerror = () => reject(new Error('image failed to load'))
    img.src = src
  })
}

function triggerDownload(file: Blob | string, name: string) {
  const url = typeof file === 'string' ? file : URL.createObjectURL(file)
  const a = document.createElement('a')
  a.href = url
  a.download = name
  document.body.appendChild(a)
  a.click()
  a.remove()
  // Revoked late: some browsers start reading the blob after click() returns.
  if (typeof file !== 'string') setTimeout(() => URL.revokeObjectURL(url), 30_000)
}

export async function saveAiImage({ src, mime, name, label, render = renderLabelled, download = triggerDownload }: {
  src: string, mime: string, name: string, label: string,
  render?: (src: string, mime: string, label: string) => Promise<Blob>,
  download?: (file: Blob | string, name: string) => void,
}) {
  let file: Blob | string = src
  try {
    file = await render(src, mime, label)
  } catch {
    // keep the original
  }
  download(file, name)
}
