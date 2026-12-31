/*
 * The 12 example arches of the approved mockup, for the social list in local development
 * only: its boards are test data, and one black arch on every card says little about how
 * the list will look. Production shows the basic arch. Delete this file and
 * assets/sample-arches when each report gets its own arch (issue #641).
 */
import grass from '../assets/sample-arches/grass.svg'
import concrete from '../assets/sample-arches/concrete.svg'
import ivy from '../assets/sample-arches/ivy.svg'
import brick from '../assets/sample-arches/brick.svg'
import yellow from '../assets/sample-arches/yellow.svg'
import glass from '../assets/sample-arches/glass.svg'
import giwa from '../assets/sample-arches/giwa.svg'
import flower from '../assets/sample-arches/flower.svg'
import pink from '../assets/sample-arches/pink.svg'
import metal from '../assets/sample-arches/metal.svg'
import basalt from '../assets/sample-arches/basalt.svg'
import copper from '../assets/sample-arches/copper.svg'

export interface SampleArch { src: string; sky: string; ground: string; shadow: string }

const SAMPLES: SampleArch[] = [
  { src: grass, sky: '#9CC6FF', ground: '#6FB583', shadow: '#4C9464' },
  { src: concrete, sky: '#DDE7F1', ground: '#A9B6C3', shadow: '#8B99A8' },
  { src: ivy, sky: '#CFE6DA', ground: '#A9C9A0', shadow: '#86AB7E' },
  { src: brick, sky: '#FFD8B5', ground: '#DFA377', shadow: '#BE8357' },
  { src: yellow, sky: '#FFE9B0', ground: '#F3A95B', shadow: '#D58C40' },
  { src: glass, sky: '#7FB0F7', ground: '#2B62B8', shadow: '#1D4C97' },
  { src: giwa, sky: '#F9DCC4', ground: '#C9A27E', shadow: '#AB8562' },
  { src: flower, sky: '#D5E6FF', ground: '#8CC79A', shadow: '#69A878' },
  { src: pink, sky: '#FFE1E6', ground: '#F2B8A0', shadow: '#D8977D' },
  { src: metal, sky: '#F6DDB0', ground: '#8D8478', shadow: '#6F675D' },
  { src: basalt, sky: '#8FD0D6', ground: '#5FA98C', shadow: '#468A70' },
  { src: copper, sky: '#E6E0F5', ground: '#B7A8D6', shadow: '#998ABD' },
]

/** The same board always gets the same example. */
export function sampleArch(boardId: string | number): SampleArch | undefined {
  if (!import.meta.env.DEV) return undefined
  let hash = 0
  for (const ch of String(boardId)) hash = (hash * 31 + ch.charCodeAt(0)) >>> 0
  return SAMPLES[hash % SAMPLES.length]
}
