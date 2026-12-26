// ClamAV as `deltapatcher clamav status` tells of it, in the words of the settings page.
export interface ClamStatus {
  installed: boolean
  own: boolean
  version: string
  newest: string
  system: string
  signatures: number
  can_install: boolean
  download_bytes: number
  how: string
}

// the versions of an update that waits for the ClamAV DeltaPatcher fetched, when the settings let it look at files
export function clamUpdate(s: ClamStatus | null, settings: Record<string, unknown>): { from: string; to: string } | null {
  if (!s || !s.own || s.version === s.newest || settings.check_files === false || settings.clamav === 'no') return null
  return { from: s.version, to: s.newest }
}

// whether the Update page has the switch that leaves this project out: only where ClamAV looks at files at all
export function clamHere(s: ClamStatus | null, settings: Record<string, unknown>): boolean {
  return Boolean(s?.installed) && settings.check_files !== false && settings.clamav !== 'no'
}

export function clamWords(s: ClamStatus): { here: string; install: string; line: string } {
  const ready = s.own && s.signatures > 0
  const here = ready ? `ClamAV ${s.version} is installed` : s.installed ? "This computer's ClamAV is used" : 'Not installed'
  const mb = Math.round(s.download_bytes / 1048576 / 10) * 10
  let install = ''
  if (s.can_install && s.own && !ready) install = 'Finish installing'
  else if (s.can_install && s.own && s.version !== s.newest) install = `Update to ${s.newest}`
  else if (s.can_install && !s.installed) install = `Install ClamAV (${mb} MB)`
  return { here, install, line: !s.installed && !s.can_install ? `To install it: ${s.how}.` : '' }
}
