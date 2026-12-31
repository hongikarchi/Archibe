/**
 * Saves the persona arch scene as a square PNG, built on the device from the arch
 * <svg> on screen: sky, ground, shadow and the arch, upright, no text.
 */
import { ARCH_HEAD_RISE } from '../components/archColors.ts'
import { readPersonaArch } from './personaArch.ts'

const SIZE = 1080
const GROUND = 0.25   // ground height / image height
const ARCH = 0.5      // arch width / image width, smaller under a tall head part

export function archFileName(name?: string | null): string {
  const slug = (name || '').toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '-').replace(/^-+|-+$/g, '')
  return `archibe-${slug || 'persona-arch'}.png`
}

/** Placement in the square, the same as ArchScene.module.css gives it on screen. */
export function squareLayout(personaArch: unknown) {
  const parts = readPersonaArch(personaArch)
  const stage = SIZE * (1 - GROUND)
  const width = Math.min(SIZE * ARCH, (stage * 0.92) / (parts?.head ? ARCH_HEAD_RISE[parts.head] : 1))
  const centre = SIZE * (parts?.side ? 0.42 : 0.5)
  const bottom = stage + stage * GROUND * 0.35
  const unit = width / 16
  // The arch is drawn in "4 3.9 16 16.2"; this box puts that area at its place in the
  // square, and whatever reaches outside it (head part, side object) comes along.
  const viewBox = [4 - (centre - width / 2) / unit, 3.9 - (bottom - width * 16.2 / 16) / unit, SIZE / unit, SIZE / unit]
  return { size: SIZE, ground: SIZE * GROUND, width, centre, bottom, viewBox }
}

/* A lone SVG has no stylesheet: write what the CSS classes paint onto each shape. */
function standaloneSvg(source: SVGSVGElement, viewBox: number[]): string {
  const clone = source.cloneNode(true) as SVGSVGElement
  const from = source.querySelectorAll('*')
  clone.querySelectorAll<SVGElement>('*').forEach((node, i) => {
    const css = getComputedStyle(from[i])
    node.removeAttribute('class')
    node.style.fill = css.fill
    node.style.stroke = css.stroke
    node.style.strokeWidth = css.strokeWidth
  })
  clone.removeAttribute('class')
  clone.removeAttribute('style')
  clone.setAttribute('viewBox', viewBox.join(' '))
  clone.setAttribute('width', String(SIZE))
  clone.setAttribute('height', String(SIZE))
  return new XMLSerializer().serializeToString(clone)
}

export async function saveArchImage(svg: SVGSVGElement, personaArch: unknown, name?: string | null) {
  const layout = squareLayout(personaArch)
  const vars = getComputedStyle(svg)
  const color = (token: string) => vars.getPropertyValue(token).trim()

  const image = new Image()
  // Not image.decode(): Safari can reject it for an SVG.
  const loaded = new Promise((resolve, reject) => { image.onload = resolve; image.onerror = reject })
  image.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(standaloneSvg(svg, layout.viewBox))}`
  await loaded

  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = layout.size
  const ctx = canvas.getContext('2d')
  if (!ctx) throw new Error('no 2d context')
  ctx.fillStyle = color('--scene-sky')
  ctx.fillRect(0, 0, layout.size, layout.size)
  ctx.fillStyle = color('--scene-ground')
  ctx.fillRect(0, layout.size - layout.ground, layout.size, layout.ground)
  ctx.fillStyle = color('--scene-shadow')
  ctx.beginPath()
  const radius = layout.width * 0.54
  ctx.ellipse(layout.centre, layout.bottom, radius, radius / 6, 0, 0, Math.PI * 2)
  ctx.fill()
  ctx.drawImage(image, 0, 0)

  const blob = await new Promise<Blob | null>(resolve => canvas.toBlob(resolve, 'image/png'))
  if (!blob) throw new Error('no image data')
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = archFileName(name)
  link.click()
  // iOS reads the file only after the user confirms the download.
  setTimeout(() => URL.revokeObjectURL(url), 60000)
}
