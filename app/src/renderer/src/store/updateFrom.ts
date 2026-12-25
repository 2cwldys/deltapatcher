// Where newer DeltaPatchers come from (the setting update_from): the releases, or a branch's newest build.

// The switch in Settings, Releases or Branch: what the setting says, or while it is empty where the last check
// looked (a copy built from a branch follows it)
export function followed(setting: string, lookedAt: string): { branch: boolean; name: string } {
  const at = setting.trim() || lookedAt
  const branch = at !== '' && at.toLowerCase() !== 'releases'
  return { branch, name: branch ? at : '' }
}

// what is wrong with update_from as typed ('' when nothing): the engine's own rule, said while it is typed
export function updateFromProblem(text: string): string {
  const t = text.trim()
  if (!t || t.toLowerCase() === 'releases') return ''
  const ok = /^[A-Za-z0-9][A-Za-z0-9._/-]{0,99}$/.test(t) && !/\.\.|\/\/|\/\.|[/.]$|\.lock$/.test(t)
  return ok ? '' : "A branch's name, such as main: letters, digits and . _ - / only."
}

// what a check found, as the sidebar offers it; null when there is nothing to update to
export interface AppUpdate {
  current: string
  latest: string
  url: string
  // this copy is a git clone, updated by git
  source: boolean
}

export function offered(data: Record<string, unknown>): AppUpdate | null {
  if (!data.newer) return null
  return { current: String(data.current), latest: String(data.latest), url: String(data.url), source: data.source === true }
}

// the two builds side by side: of one branch, its name stands once ('main 1a2b3c4', '5d6e7f8')
export function fromTo(u: { current: string; latest: string }): [string, string] {
  const branch = u.latest.includes(' ') ? u.latest.slice(0, u.latest.lastIndexOf(' ') + 1) : ''
  return [u.current, branch && u.current.startsWith(branch) ? u.latest.slice(branch.length) : u.latest]
}

// the settings a new check follows when one is changed
export const UPDATE_KEYS = ['update_from', 'check_updates']
