/** Pages anyone can open, logged in or out: no guard or boot redirect may take them over. */
export const PUBLIC_PATHS = ['/terms', '/privacy']

export function isPublicPath(pathname: string): boolean {
  return PUBLIC_PATHS.includes(pathname.replace(/\/+$/, ''))
}
