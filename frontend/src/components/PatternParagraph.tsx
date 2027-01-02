import type { ComponentPropsWithoutRef } from 'react'
import { useTranslation } from '../i18n/index.ts'

// Hidden (issue #691). The server has its own switch, PATTERN_PARAGRAPH_ENABLED in
// backend/apps/recommendation/services/pattern_paragraph/; turn both on to bring it back.
// Stored reports still carry the text, so the screen has to hide it itself.
const SHOW_PATTERN_PARAGRAPH = false

type Props = ComponentPropsWithoutRef<'p'> & { text?: string }

/** The pattern paragraph of a persona report (report page and result card). */
export default function PatternParagraph({ text, ...props }: Props) {
  const { t } = useTranslation()
  if (!SHOW_PATTERN_PARAGRAPH) return null
  return <p {...props}>{text || t('persona.patternEmpty')}</p>
}
