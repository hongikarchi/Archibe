/** Pages anyone can open, logged in or out: no guard or boot redirect may take them over. */
export const PUBLIC_PATHS = ['/terms', '/privacy']

// A person's profile (not /user/me): logged out, it shows the public version.
const PUBLIC_PROFILE = /^\/user\/\d+$/

export function isPublicPath(pathname: string): boolean {
  const path = pathname.replace(/\/+$/, '')
  return PUBLIC_PATHS.includes(path) || PUBLIC_PROFILE.test(path)
}
