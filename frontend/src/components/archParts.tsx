/*
 * Arch parts (issue #641): persona body patterns, head parts, the things beside the arch
 * and the special arch's bag, ported shape for shape from the approved drawings. Same
 * viewBox as Arch.tsx, the only component that renders these. Fixed colors live here and
 * in archColors.ts.
 */
import { ARCH_PALETTES } from './archColors.ts'
import type { SpecialArchColors } from './archColors.ts'
import type { ArchBody, ArchColor, ArchHead, ArchSide, PersonaArch } from '../utils/personaArch.ts'
import { archColorsOf } from '../utils/personaArch.ts'
import type { SpecialArch } from '../utils/specialArch.ts'

const n = (v: number) => +v.toFixed(2)
const at = (deg: number, r: number): [number, number] =>
  [n(12 + r * Math.cos(deg * Math.PI / 180)), n(12 - r * Math.sin(deg * Math.PI / 180))]
const range = (a: number, b: number, step: number) => {
  const out: number[] = []
  for (let i = a; i <= b + 1e-6; i += step) out.push(i)
  return out
}
const rect = (x: number, y: number, w: number, h: number, fill: string, key?: string | number) =>
  <rect key={key} x={n(x)} y={n(y)} width={n(w)} height={n(h)} fill={fill} />
const box = (x: number, y: number, w: number, h: number, rx: number, fill: string) =>
  <rect x={x} y={y} width={w} height={h} rx={rx} fill={fill} />
const dot = (x: number, y: number, r: number, fill: string, key?: string | number) =>
  <circle key={key} cx={x} cy={y} r={r} fill={fill} />
const line = (d: string, stroke: string, width: number, key?: string | number) =>
  <path key={key} d={d} fill="none" stroke={stroke} strokeWidth={width} strokeLinecap="round" strokeLinejoin="round" />

/* ── Body patterns (clipped to the arch outline by Arch.tsx) ─────────────── */
function wood() {
  return <>
    {['#B87440', '#CB8950', '#AC6836', '#C48049', '#B06C3A', '#CB8950'].map((c, i) => rect(4 + i * 2.67, 3, 2.7, 18, c, i))}
    {line('M6.67 3v18M9.33 3v18M12 3v18M14.67 3v18M17.33 3v18', '#8A5028', .22)}
    {line('M5.3 12.6c.5-.8.9-.8 1 0s-.6 1-.9.3M18.2 9.6c-.5.7 0 1.4.5 1.1M5.2 17.2v1.5M18.7 15.4v2.2M10.6 5.6v1M13.4 6.3v.8', '#8A5028', .26)}
  </>
}

function stone() {
  const cols = ['#D9CCB4', '#C8B99D', '#E4DAC6']
  const joints = range(1, 6, 1).map(i => { const [x, y] = at(180 - i * 180 / 7, 9); return `M12 12L${x} ${y}` }).join('')
  return <>
    {range(0, 6, 1).map(i => {
      const [x1, y1] = at(180 - i * 180 / 7, 9)
      const [x2, y2] = at(180 - (i + 1) * 180 / 7, 9)
      return <path key={i} d={`M12 12L${x1} ${y1}L${x2} ${y2}z`} fill={cols[i % 3]} />
    })}
    {rect(3, 12, 6, 2.7, cols[1])}{rect(3, 14.7, 6, 2.6, cols[2])}{rect(3, 17.3, 6, 3, cols[0])}
    {rect(15, 12, 6, 2.7, cols[2])}{rect(15, 14.7, 6, 2.6, cols[0])}{rect(15, 17.3, 6, 3, cols[1])}
    {rect(8.6, 13.4, 6.8, 4, cols[0])}
    {line(joints + 'M3 12h6M15 12h6M3 14.7h5.4M15.6 14.7h5.4M3 17.3h6M15 17.3h6M8.4 13.4v3.4M15.6 13.4v3.4', '#A19073', .32)}
  </>
}

function brick() {
  let d = ''
  range(0, 9, 1).forEach(i => {
    const y = 4 + i * 1.75
    d += `M3 ${n(y)}h18`
    range(0, 6, 1).forEach(j => { d += `M${n(3.4 + j * 3 + (i % 2) * 1.5)} ${n(y)}v1.75` })
  })
  return <>
    {rect(3, 3, 18, 18, '#C4613F')}
    {rect(6.4, 5.75, 3, 1.75, '#B25233')}{rect(16.9, 9.25, 3, 1.75, '#D27450')}{rect(3.4, 14.5, 3, 1.75, '#D27450')}{rect(15.4, 16.25, 3, 1.75, '#B25233')}
    {line(d, '#F0CDBA', .3)}
  </>
}

function earth() {
  return <>
    {['#E3B97F', '#CF9A5B', '#DDAE6E', '#BC8344', '#D7A566', '#C48E4E', '#E0B478'].map((c, i) =>
      <path key={i} d={`M3 ${n(3 + i * 2.45)}c3-.9 5 .8 9 .1s6-.8 9 .1V21H3z`} fill={c} />)}
    {[[6, 10.2], [18, 8.6], [5.4, 15.4], [18.7, 14.3], [11, 6], [14.2, 5.4], [6.6, 18.4], [17.4, 18]].map(([x, y], i) => dot(x, y, .24, '#9A6A33', i))}
  </>
}

function concrete() {
  return <>
    {rect(3, 3, 18, 18, '#B9BFC6')}{rect(3, 3, 6, 5.5, '#C5CBD1')}{rect(15, 8.5, 6, 6.3, '#C5CBD1')}{rect(3, 14.8, 6, 6, '#AEB5BD')}
    {line('M3 8.5h18M3 14.8h18M9 3v5.5M15 3v5.5', '#8E97A1', .28)}
    {[[5.6, 10.2], [5.6, 13.2], [18.4, 10.2], [18.4, 13.2], [5.6, 16.4], [18.4, 16.4], [10.4, 6.9], [13.6, 6.9]].map(([x, y], i) => dot(x, y, .36, '#747E89', i))}
  </>
}

function glass() {
  return <>
    {rect(3, 3, 18, 18, '#B4E0EF')}
    <path d="M3 13L13 3h3.4L3 16.4zM14 21L21 14v3.6L17.600 21zM3 18.200L18.200 3H19.400L3 19.400z" fill="#E6F7FC" />
    {line('M8 3v5.5M16 3v5.5M12 3v5M3 9.300h18M3 15h18', '#5E9DB8', .34)}
  </>
}

function metal() {
  return <>
    {range(0, 13, 1).map(i => rect(4 + i * 1.23, 3, .64, 18, '#6B7786', i))}
    {rect(3, 13.9, 18, 1.5, '#454E5A')}
    {[5.2, 7.2, 16.8, 18.8].map(x => dot(x, 14.65, .32, '#C2CBD6', x))}
  </>
}

function plaster() {
  return <>
    {rect(3, 3, 18, 18, '#FBF6EA')}{rect(3, 16, 18, 5, '#EADFC9')}
    {line('M6 9.200c.8-.9 1.400-.9 2-.5M16.600 7.400c.7 0 1.300.5 1.600 1.100M5.400 13c.6-.4 1.200-.4 1.700 0M17.200 12.600c.6-.3 1.100-.2 1.500.2', '#DDD0B5', .34)}
  </>
}

const PATTERNS: Record<Exclude<ArchBody, 'basic' | 'color'>, () => React.JSX.Element> =
  { wood, stone, brick, earth, concrete, glass, metal, plaster }

/** Everything inside the outline of a body other than 'basic'. */
export function ArchBodyPattern({ body, color }: { body: ArchBody; color: ArchColor | null }) {
  if (body === 'basic') return null
  if (body === 'color') return rect(3, 3, 18, 18, ARCH_PALETTES[color].base)
  return PATTERNS[body]()
}

/* ── Head parts ──────────────────────────────────────────────────────────── */
const LEAF = ['#3C9C63', '#57B878', '#2E8B57']
const leaf = (x: number, y: number, r: number, i: number, key: string) =>
  <ellipse key={key} cx={n(x)} cy={n(y)} rx=".78" ry=".5" transform={`rotate(${n(r)} ${n(x)} ${n(y)})`} fill={LEAF[i % 3]} />
/* A strand hanging down one side (never over the window). */
const strand = (x: number, y: number, end: number, k: number) => (
  <g key={x}>
    {line(`M${x} ${y}V${end}`, '#2E8B57', .24)}
    {range(0, Math.floor((end - y) / .92), 1).map(i => {
      const l = i % 2 ? 1 : -1
      return leaf(x + l * .5, y + i * .92, l * 32, i + k, `s${i}`)
    })}
  </g>
)
const tuft = (deg: number, scale: number, fill: string) => {
  const [x, y] = at(deg, 7.7)
  return (
    <g key={deg} transform={`translate(${x} ${y}) rotate(${90 - deg}) scale(${scale})`}>
      <path d="M-1.100 .3C-1.300-.8-1.700-1.400-2.300-1.800-1.200-1.800-.6-1.200-.4-.5-.4-1.700-.2-2.600.4-3.300.6-2.400.6-1.400.5-.6.9-1.300 1.500-1.700 2.300-1.800 1.700-1.200 1.300-.6 1.200.3z" fill={fill} />
    </g>
  )
}

function vine() {
  return <>
    {strand(4.55, 9.6, 17.2, 0)}{strand(6.55, 7.9, 12.4, 1)}{strand(17.5, 7.9, 13.6, 2)}{strand(19.45, 9.6, 15.4, 1)}
    {range(20, 160, 7.778).map((d, i) => { const [x, y] = at(d, i % 2 ? 8.35 : 7.35); return leaf(x, y, 90 - d + (i % 2 ? 35 : -35), i, `a${i}`) })}
    {range(24, 156, 7.333).map((d, i) => { const [x, y] = at(d, 7.85); return leaf(x, y, 180 - d, i + 1, `b${i}`) })}
  </>
}

function little() {
  return <>{range(58, 122, 10.67).map((d, i) => tuft(d, [.5, .62, .78, .62, .74, .6, .5][i], i % 2 ? '#4DB373' : '#2F8F57'))}</>
}

function roof() {
  const [x1, y1] = at(172, 8.25)
  const [x2, y2] = at(8, 8.25)
  const arc = `M${x1} ${y1}A8.250 8.250 0 0 1 ${x2} ${y2}`
  return <>
    <path d={arc} fill="none" stroke="#2A323D" strokeWidth="2.500" strokeLinecap="round" />
    <path d={arc} fill="none" stroke="#4A5666" strokeWidth="1.700" strokeLinecap="round" />
    {range(14, 166, 12.66).map(d => {
      const [a, b] = at(d, 7.4)
      const [c, e] = at(d, 9.1)
      return line(`M${a} ${b}L${c} ${e}`, '#2A323D', .34, d)
    })}
  </>
}

function chimney() {
  return <>
    <rect x="15" y="1.700" width="2.600" height="5" fill="#A34C2E" />
    <rect x="14.500" y="1" width="3.600" height="1.200" rx=".3" fill="#74301C" />
  </>
}

function antenna() {
  return <>
    {line('M12 4.200V1.100', '#0B0C0E', .55)}
    <circle cx="12" cy=".6" r=".95" fill="#FF5A4D" />
  </>
}

type HeadOwner = PersonaArch | SpecialArch

/* The tower takes the color of its body (a shade darker on white plaster). */
function castle(parts: HeadOwner) {
  const { base, edge } = 'body' in parts ? archColorsOf(parts) : parts.colors
  const fill = 'body' in parts && parts.body === 'plaster' ? '#E6D9BD' : base
  return <>
    {rect(8.6, 1.5, 6.8, 5, fill)}
    {[8.1, 10.95, 13.8].map(x => rect(x, -.3, 2.1, 2.2, fill, x))}
    {rect(8.1, 1.5, 7.8, .95, edge)}
  </>
}

function pinwheel() {
  return <>
    {line('M12 5V.6', '#8A5A33', .5)}
    {['#FF6B5E', '#FFC83D', '#2F80F5', '#3FB68B'].map((c, i) =>
      <path key={c} d="M12 .2V-2.5C14-2.500 14.700-1.300 14.300 .2z" transform={`rotate(${i * 90} 12 .2)`} fill={c} />)}
    <circle cx="12" cy=".2" r=".5" fill="#fff" />
  </>
}

function bird() {
  return <>
    {line('M11.500 3.500v.8M12.500 3.500v.8', '#C96A1E', .28)}
    <path d="M9.900 2.300L7.900 1.300 8.500 3.100z" fill="#2563B8" />
    <ellipse cx="11.700" cy="2.300" rx="2.300" ry="1.500" fill="#3B82E0" />
    <circle cx="13.500" cy="1.100" r="1.150" fill="#3B82E0" />
    <path d="M14.500 .8l1.200.45-1.200.4z" fill="#FFB02E" />
    <circle cx="13.800" cy=".9" r=".2" fill="#0B0C0E" />
    <path d="M10.200 2.200c.8 1 2 1 2.700.1-.8-.7-1.900-.8-2.700-.1z" fill="#8FBEF7" />
  </>
}

const HEADS: Record<ArchHead, (parts: HeadOwner) => React.JSX.Element> =
  { vine, little, roof, chimney, antenna, castle, pinwheel, bird }
/* Drawn before the body; the others sit on top of it. */
const BEHIND: ReadonlySet<ArchHead> = new Set<ArchHead>(['chimney', 'antenna', 'castle', 'pinwheel'])

/** The head part, if it belongs in this layer. Rendered once before and once after the body. */
export function ArchHeadPart({ parts, behind }: { parts: HeadOwner; behind: boolean }) {
  if (!parts.head || BEHIND.has(parts.head) !== behind) return null
  return HEADS[parts.head](parts)
}

/* ── Things beside the arch ──────────────────────────────────────────────── */
const SIDES: Record<ArchSide, () => React.JSX.Element> = {
  mailbox: () => <>
    {rect(22.5, 15, .7, 4.9, '#7A5231')}
    <path d="M20.900 15.600v-2.300a1.500 1.500 0 0 1 1.500-1.500h1.200a1.500 1.500 0 0 1 1.500 1.500v2.300z" fill="#E5483A" />
    <path d="M21.500 15.600v-2.200a.95.95 0 0 1 1.900 0v2.200z" fill="#B92F25" />
    {line('M25.100 14v-2.200h1', '#FFC83D', .45)}
  </>,
  easel: () => <>
    {line('M22 16l-1 3.900M24.600 16l1 3.900M23.300 11v-.8', '#7A5231', .5)}
    {box(20.8, 11, 5, 5.4, .25, '#8A5A33')}
    {rect(21.4, 11.6, 3.8, 4.2, '#FFF3D6')}
    {dot(24.2, 12.8, .7, '#FF6B5E')}
    <path d="M21.400 15.800v-1.500l1.300-1.200 1.200 1.300.6-.5.7.7v1.200z" fill="#2F80F5" />
  </>,
  suitcase: () => <>
    {line('M22.300 14.500v-1.700h2v1.700', '#5B3A20', .5)}
    {box(20.8, 14.5, 5, 5.2, .7, '#E08A3C')}
    {rect(21.8, 14.5, .55, 5.2, '#8F4F1C')}{rect(24.25, 14.5, .55, 5.2, '#8F4F1C')}
  </>,
  books: () => <>
    {box(20.9, 18.5, 5, 1.4, .25, '#2F80F5')}{box(21.3, 17.1, 4.3, 1.4, .25, '#FFC83D')}{box(20.7, 15.7, 4.6, 1.4, .25, '#E5483A')}
    {rect(21.6, 15.7, .45, 1.4, '#fff')}{rect(24.6, 17.1, .4, 1.4, '#fff')}{rect(21.9, 18.5, .45, 1.4, '#fff')}
  </>,
  lamp: () => <>
    {rect(23.05, 13, .5, 6.5, '#3A414B')}
    {box(21.9, 19.2, 2.8, .7, .3, '#3A414B')}
    <path d="M22.200 10.300h2.200l1.300 3.200h-4.800z" fill="#FFC83D" />
  </>,
  bench: () => <>
    {rect(21.3, 17.4, .5, 2.5, '#3A414B')}{rect(25.5, 17.4, .5, 2.5, '#3A414B')}
    {rect(21.3, 14.5, .4, 3, '#3A414B')}{rect(25.6, 14.5, .4, 3, '#3A414B')}
    {box(20.8, 14.4, 5.7, .8, .2, '#B87440')}{box(20.8, 15.6, 5.7, .8, .2, '#B87440')}{box(20.6, 17, 6.1, .85, .2, '#CB8950')}
  </>,
  ball: () => <>
    {dot(23.1, 17.9, 2, '#FF8A3D')}
    {line('M23.100 15.900v4M21.100 17.900h4M21.800 16.400c1 .9 1 2.100 0 3M24.400 16.400c-1 .9-1 2.100 0 3', '#A34A12', .26)}
  </>,
  bell: () => <>
    {line('M21 19.900v-8.200h4.400v8.200', '#7A5231', .6)}
    <path d="M21.900 16.700c.5-.5.5-1.300.5-2a.85.85 0 0 1 1.700 0c0 .7 0 1.500.5 2z" fill="#E9B23B" />
    {dot(23.2, 17, .4, '#A8741A')}
    {rect(23.05, 11.8, .35, 2, '#A8741A')}
  </>,
  cone: () => <>
    <path d="M22.700 14h.9l1.500 5.300h-3.900z" fill="#FF6B2C" />
    <path d="M22.250 15.700h1.800l.45 1.500h-2.700z" fill="#fff" />
    {box(20.6, 19.1, 5.1, .8, .2, '#D9501A')}
  </>,
  plant: () => <>
    {rect(22.8, 15.5, .6, 2.5, '#7A5231')}
    {dot(23.1, 13.4, 2.1, '#3C9C63')}{dot(22.3, 12.9, .7, '#57B878')}
    <path d="M21.500 17.300h3.200l-.45 2.600h-2.300z" fill="#D2714A" />
  </>,
  streetlamp: () => <>
    {rect(22.85, 11.5, .55, 8.2, '#2F3742')}
    {box(21.9, 19.2, 2.4, .7, .2, '#2F3742')}
    {dot(23.1, 10.8, 1.15, '#FFE08A')}
    {rect(22.2, 9.5, 1.8, .4, '#2F3742')}
  </>,
}

/** The thing beside the arch with its little shadow. */
export function ArchSidePart({ side }: { side: ArchSide }) {
  return <>
    <ellipse cx="23.200" cy="19.900" rx="3.100" ry=".5" fill="#000" opacity=".16" />
    {SIDES[side]()}
  </>
}

/* ── The special arch's bag, a building peeking out of it (drawn over the body) ── */
export function ArchBag({ colors }: { colors: SpecialArchColors }) {
  return <>
    <g transform="rotate(9 19 14)">
      <path d="M17.700 15.500v-3.600l1.450-1.250 1.450 1.250v3.600z" fill="#fff" />
      {line('M17.250 12.150l1.900-1.650 1.900 1.650', colors.roof, .65)}
      {box(18.65, 12.25, 1, 1, .15, colors.pane)}
    </g>
    {box(16.6, 13.7, 4.8, 4.2, .8, colors.bag)}
    <path d="M16.600 14.500a.8.8 0 0 1 .8-.8h3.200a.8.8 0 0 1 .8.8v.9q0 .7-.7.7h-3.400q-.7 0-.7-.7z" fill={colors.flap} />
    {dot(19, 16.1, .38, '#fff')}
  </>
}
