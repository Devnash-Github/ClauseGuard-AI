// There is no sign-in in this version, so the reviewer's name is kept in this browser only.
const KEY = 'clauseguard.reviewer'

export const getReviewer = () => localStorage.getItem(KEY) || 'Reviewer'
export const setReviewer = (name) => localStorage.setItem(KEY, name.trim())
