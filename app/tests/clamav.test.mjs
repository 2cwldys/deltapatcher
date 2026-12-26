import test from 'node:test'
import assert from 'node:assert/strict'
import { clamHere, clamUpdate, clamWords } from '../src/renderer/src/store/clamav.ts'

const none = { installed: false, own: false, version: '', newest: '1.5.5', system: '', signatures: 0, can_install: true, download_bytes: 352000000, how: 'deltapatcher clamav install' }

test('the ClamAV line says what is here, and the button what it would do', () => {
  assert.deepEqual(clamWords(none), { here: 'Not installed', install: 'Install ClamAV (340 MB)', line: '' })
  const here = { ...none, installed: true, own: true, version: '1.5.5', signatures: 1 }
  assert.deepEqual(clamWords(here), { here: 'ClamAV 1.5.5 is installed', install: '', line: '' })
  assert.equal(clamWords({ ...here, version: '1.4.0' }).install, 'Update to 1.5.5')
  assert.equal(clamWords({ ...here, installed: false, signatures: 0 }).install, 'Finish installing')
  assert.deepEqual(clamWords({ ...none, installed: true, system: '/usr/bin/clamscan' }), { here: "This computer's ClamAV is used", install: '', line: '' })
  assert.deepEqual(clamWords({ ...none, can_install: false, how: 'brew install clamav' }), { here: 'Not installed', install: '', line: 'To install it: brew install clamav.' })
})

test('a project can leave ClamAV out only where it looks at files at all', () => {
  const here = { ...none, installed: true }
  assert.equal(clamHere(here, { check_files: true, clamav: 'auto' }), true)
  assert.equal(clamHere(here, { clamav: 'no' }), false)
  assert.equal(clamHere(here, { check_files: false }), false)
  assert.equal(clamHere(none, {}), false)
  assert.equal(clamHere(null, {}), false)
})

test('a newer ClamAV is told of only for the one DeltaPatcher fetched, and only when it is used', () => {
  const old = { ...none, installed: true, own: true, version: '1.4.0', signatures: 1 }
  assert.deepEqual(clamUpdate(old, { check_files: true, clamav: 'auto' }), { from: '1.4.0', to: '1.5.5' })
  assert.equal(clamUpdate(old, { clamav: 'no' }), null)
  assert.equal(clamUpdate(old, { check_files: false }), null)
  assert.equal(clamUpdate({ ...old, version: '1.5.5' }, {}), null)
  assert.equal(clamUpdate({ ...none, installed: true, system: '/usr/bin/clamscan' }, {}), null)
  assert.equal(clamUpdate(null, {}), null)
})
