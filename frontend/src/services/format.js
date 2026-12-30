const dateTime = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })

export const formatDate = (value) => (value ? dateTime.format(new Date(value)) : '')
export const formatSize = (bytes) =>
  bytes < 1024 * 1024 ? `${Math.ceil(bytes / 1024)} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`
export const plural = (count, word) => `${count} ${word}${count === 1 ? '' : 's'}`

export function clauseLocation(clause) {
  if (!clause.page_start) return clause.paragraph_start ? `Paragraph ${clause.paragraph_start}` : ''
  return clause.page_start === clause.page_end
    ? `Page ${clause.page_start}`
    : `Pages ${clause.page_start}–${clause.page_end}`
}
