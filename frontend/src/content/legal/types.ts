/** Shape of a legal document rendered by pages/LegalPage.tsx. Plain text only, no HTML. */
export interface LegalTable {
  head: string[]
  rows: string[][]
}

export interface LegalSection {
  title: string
  body?: string[]
  list?: string[]
  table?: LegalTable
}

export interface LegalDoc {
  title: string
  intro: string[]
  sections: LegalSection[]
}

export type LegalLanguage = 'ko' | 'en'
