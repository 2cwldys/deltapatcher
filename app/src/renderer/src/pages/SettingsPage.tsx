import { useEffect, useState } from 'react'
import { ChevronDown, ChevronUp, FileText, FolderKanban, FolderOpen, Info, Magnet, RotateCcw, Settings2, ShieldCheck, SlidersHorizontal, Trash2, TriangleAlert } from 'lucide-react'
import { running, SchemaItem, useApp, Value } from '../store/app'
import { removeProject, resetAll, sentences } from '../store/projectActions'
import { folderNameProblem } from '../store/folders'
import { sizeProblem } from '../store/backups'
import { followed, updateFromProblem } from '../store/updateFrom'
import { useFold } from '../store/folds'
import { clamWords } from '../store/clamav'
import { HIDDEN, splitMore, wordsOf } from '../store/settingWords'
import { copiesBytes, copiesFolder, portProblem, seedsProblem, torrentNameProblem, torrentSwitches } from '../store/seeding'
import BackupsSection from '../components/BackupsSection'
import { Button, Card, Chip, Field, FieldLabel, human, lineAndInfo, Segmented, SettingChoice, SettingToggle } from '../components/ui'
import type { AppInfo } from '@shared/types'

const SECTIONS: Record<string, string> = {
  project: 'Project',
  update: 'Update',
  publish: 'Publish',
  server: 'Server',
  window: 'Window',
  general: 'Projects',
  backup: 'Backups',
  torrent: 'Torrents'
}
// DeltaPatcher's own settings, in the main file whichever project is shown
const APP_SECTIONS = ['window', 'general']
// settings that take one of a few words, never typed: the engine refuses anything else
const CHOICES: Record<string, { value: string; label: string }[]> = {
  torrents: [{ value: 'allow', label: 'Allow' }, { value: 'refuse', label: 'Refuse' }],
  clamav: [{ value: 'auto', label: 'If installed' }, { value: 'yes', label: 'Always' }, { value: 'no', label: 'Never' }]
}
// what is wrong with a typed value, said under it while it stays unsaved: the engine's own rules
const CHECKS: Record<string, (v: string) => string> = {
  install_folder: folderNameProblem,
  backup_max_size: sizeProblem,
  seeds: seedsProblem,
  torrent_name: torrentNameProblem,
  torrent_port: portProblem
}

// A setting in plain words (store/settingWords.ts): its label, its own name small beside it, one short line
// under it, and the engine's whole explanation behind the (i). blocked: a switch that cannot work in this copy,
// or not yet, and why (start_with_system, run from source; torrents before releases are signed).
function Setting(props: { s: SchemaItem; blocked?: string }): JSX.Element {
  const s = props.s
  const words = wordsOf(s.key)
  if (CHOICES[s.key]) {
    const choice = <SettingChoice setting={s.key} label={words.label} showSetting hint={sentences(s.what)} line={words.line} options={CHOICES[s.key]} />
    return s.key === 'clamav' ? <div className="min-w-0">{choice}<ClamAv /></div> : choice
  }
  if (typeof s.default === 'boolean') {
    return <SettingToggle setting={s.key} label={words.label} showSetting hint={sentences(s.what)} line={words.line} blocked={props.blocked} />
  }
  if (s.key === 'seed_copies') return <SeedCopies s={s} />
  if (s.key === 'update_from') return <UpdateFrom s={s} />
  return (
    <Field label={words.label} setting={s.key} showSetting hint={sentences(s.what)} line={words.line} mono
      type={typeof (s.default as Value) === 'number' ? 'number' : 'text'}
      browse={FOLDERS.includes(s.key) ? 'folder' : undefined}
      check={CHECKS[s.key]} />
  )
}

// Where newer DeltaPatchers come from (update_from): the releases, or a branch, whose name is typed under the switch
// (main until another is). The button in the sidebar offers what is there, and works the same for both.
function UpdateFrom(props: { s: SchemaItem }): JSX.Element {
  const words = wordsOf(props.s.key)
  const setting = useApp((st) => String(st.settings.update_from ?? ''))
  const { branch, name } = followed(setting, useApp((st) => st.updatesFrom))
  const set = useApp((st) => st.set)
  const [line, info] = lineAndInfo(sentences(props.s.what), words.line)
  const [draft, setDraft] = useState<string | null>(null)
  const problem = draft === null ? '' : draft.trim() ? updateFromProblem(draft) : 'The branch to follow, such as main.'
  // a name is saved when it is left or Enter is pressed: half a name is another branch
  const save = (): void => {
    const typed = (draft ?? '').trim()
    if (draft === null || !typed || problem) return
    if (typed !== name) set('update_from', typed)
    setDraft(null)
  }
  return (
    <div className="min-w-0">
      <FieldLabel label={words.label} setting={props.s.key} info={info} />
      <div className="flex flex-wrap items-center gap-2">
        <Segmented value={branch ? 'branch' : 'releases'}
          options={[{ value: 'releases', label: 'Releases' }, { value: 'branch', label: 'Branch' }]}
          onChange={(v) => {
            setDraft(null)
            if ((v === 'branch') !== branch) set('update_from', v === 'branch' ? 'main' : 'releases')
          }} />
        {branch && (
          <input className="input min-w-0 flex-1 font-mono text-[13px]" aria-label="The branch to follow" spellCheck={false}
            value={draft ?? name} onChange={(e) => setDraft(e.target.value)} onBlur={save}
            onKeyDown={(e) => {
              if (e.key === 'Enter') save()
            }} />
        )}
      </div>
      {problem ? <p className="hint text-rose-300">{problem}</p> : line && <p className="hint">{line}</p>}
    </div>
  )
}

// a folder chosen with Browse here: these settings are typed on no other page
const FOLDERS = ['backup_dir']

// Seed copies (seed_copies): never typed into, so a half-typed path never reaches the settings. Browse picks a
// folder and saves it at once (the engine checks it first and says why when it refuses it: then nothing changes);
// Clear empties it (every copy back inside its project's folder); Open shows it. Under it, how much the copies take
// now (the seed run's rows say it, only while a run seeds from a copy).
function SeedCopies(props: { s: SchemaItem }): JSX.Element {
  const words = wordsOf(props.s.key)
  const value = useApp((st) => String(st.settings.seed_copies ?? '').trim())
  const mainPath = useApp((st) => st.mainPath)
  const bytes = useApp((st) => copiesBytes(st.seedRows))
  const [problem, setProblem] = useState('')
  const [saving, setSaving] = useState(false)
  const [line, info] = lineAndInfo(sentences(props.s.what), words.line)
  const save = async (folder: string): Promise<void> => {
    setSaving(true)
    const r = await useApp.getState().side(['config', 'set', `seed_copies=${folder}`])
    setSaving(false)
    if (!r.ok) return setProblem(sentences(String(r.message ?? 'Not saved.')))
    setProblem('')
    useApp.setState({ settings: { ...useApp.getState().settings, seed_copies: folder } })
  }
  const browse = async (): Promise<void> => {
    const folder = await window.api.pickFolder(copiesFolder(value, mainPath))
    if (folder) await save(folder)
  }
  return (
    <div className="min-w-0">
      <FieldLabel label={words.label} setting={props.s.key} info={info} />
      <div className="flex flex-wrap gap-2">
        <input className="input min-w-0 flex-1 font-mono text-[13px]" value={value} readOnly
          placeholder="Empty: inside each game's folder" />
        <Button icon={FolderOpen} disabled={saving} onClick={() => void browse()} title="Pick the folder for every seed copy">
          Browse
        </Button>
        {value && <Button variant="ghost" disabled={saving} onClick={() => void save('')} title="Every seed copy inside its game's folder">Clear</Button>}
        {value && (
          <Button variant="ghost" icon={FolderOpen} title="Open the seed copies folder"
            onClick={() => void window.api.open(copiesFolder(value, mainPath))}>Open</Button>
        )}
      </div>
      {problem ? <p className="hint text-rose-300">{problem}</p> : line && <p className="hint">{line}</p>}
      {bytes !== null && <p className="hint">{`The seed copies take ${human(bytes)} now.`}</p>}
    </div>
  )
}

// ClamAV itself, under its setting: whether it is here, and a button that fetches it from its makers (or takes away the
// one DeltaPatcher fetched). A system's own is only named.
function ClamAv(): JSX.Element | null {
  const now = useApp((s) => s.clam)
  const doing = useApp((s) => s.clamDoing)
  const stopped = useApp((s) => s.stopped)
  const busy = useApp((s) => s.busy)
  const act = useApp((s) => s.clamAct)
  useEffect(() => {
    void useApp.getState().loadClam()
  }, [])
  if (!now) return null
  const off = Boolean(doing || busy) || stopped
  const words = clamWords(now)
  return (
    <div className="mt-3 flex flex-wrap items-center gap-2">
      <Chip kind={now.installed ? 'ok' : 'muted'}>{words.here}</Chip>
      {words.install && (
        <Button small icon={ShieldCheck} disabled={off} onClick={() => void act('install')}
          title="From its makers, Cisco Talos. A program of its own, under the GNU GPL version 2">
          {doing === 'install' ? 'Installing...' : words.install}
        </Button>
      )}
      {now.own && (
        <Button small variant="ghost" icon={Trash2} disabled={off} onClick={() => void act('remove')}
          title="Delete the ClamAV DeltaPatcher installed, with its signatures">{doing === 'remove' ? 'Removing...' : 'Remove'}</Button>
      )}
      {words.line && <p className="hint w-full">{words.line}</p>}
    </div>
  )
}

// BitTorrent in this copy, tested when asked: the engine's self-test (a session on 127.0.0.1, a small torrent made
// and checked). With torrents refused it makes no session, and says so.
function TorrentTest(): JSX.Element {
  const [said, setSaid] = useState<{ ok: boolean; text: string } | null>(null)
  const [testing, setTesting] = useState(false)
  const test = async (): Promise<void> => {
    setTesting(true)
    const r = await useApp.getState().run('', ['version', '--torrent'], { quiet: true })
    setTesting(false)
    if (r.ok) return setSaid({ ok: true, text: 'BitTorrent works here' })
    const steps = (r.data.torrent_test?.steps ?? []) as { step: string; ok: boolean; detail: string }[]
    const bad = steps.find((x) => !x.ok)
    setSaid({ ok: false, text: bad ? `It failed at: ${bad.step}${bad.detail ? ` (${bad.detail})` : ''}.` : sentences(String(r.message ?? 'It failed.')) })
  }
  return (
    <div className="mt-3 flex flex-wrap items-center gap-2">
      <Button small variant="ghost" icon={Magnet} disabled={testing} title="A session on this computer only, and a small torrent made and checked"
        onClick={() => void test()}>{testing ? 'Testing...' : 'Test BitTorrent'}</Button>
      {said?.ok && <Chip kind="ok">{said.text}</Chip>}
      {said && !said.ok && <p className="whitespace-pre-line text-xs text-blob-light">{said.text}</p>}
    </div>
  )
}

// A section's settings: the ones often changed, then More, which unfolds the ones rarely changed (each in the
// order of the settings file; the window remembers it as it remembers its cards)
function SectionFields(props: { sec: string; items: SchemaItem[]; blocked?: Record<string, string> }): JSX.Element {
  const { shown, more } = splitMore(props.items.map((s) => s.key))
  const byKey = (k: string): SchemaItem => props.items.find((s) => s.key === k) as SchemaItem
  const [folded, setFolded] = useFold(`settings/${props.sec}/more`, true)
  const grid = (keys: string[]): JSX.Element => (
    <div className="grid gap-5 md:grid-cols-2">
      {keys.map((k) => <Setting key={k} s={byKey(k)} blocked={props.blocked?.[k]} />)}
    </div>
  )
  return (
    <>
      {grid(shown)}
      {more.length > 0 && (
        <div className={shown.length ? 'mt-5 border-t border-ink-700/70 pt-4' : ''}>
          <button type="button" aria-expanded={!folded} onClick={() => setFolded(!folded)}
            className="flex items-center gap-1.5 rounded text-sm font-medium text-ink-300 transition-colors hover:text-slate-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-delta/40">
            {folded ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
            More
            <span className="text-xs font-normal text-ink-400">{`${more.length} rarely changed`}</span>
          </button>
          {!folded && <div className="mt-4">{grid(more)}</div>}
        </div>
      )}
    </>
  )
}

// each section's settings in a card; the Backups section's card also holds the backups themselves
function Sections(props: { names: string[]; schema: SchemaItem[]; blocked?: Record<string, string> }): JSX.Element {
  return (
    <>
      {props.names.map((sec) => {
        const items = props.schema.filter((s) => s.section === sec && !HIDDEN.includes(s.key))
        const fields = <SectionFields sec={sec} items={items} blocked={props.blocked} />
        return sec === 'backup' ? (
          <BackupsSection key={sec}>{fields}</BackupsSection>
        ) : (
          <Card key={sec} fold={`settings/${sec}`} title={SECTIONS[sec] ?? sec} icon={SlidersHorizontal}>
            {fields}
          </Card>
        )
      })}
    </>
  )
}

const RESET =
  'DeltaPatcher as it was just installed: every project but Default leaves, and the settings go back to their defaults.\n' +
  'The folders projects update or release are never touched, nor the signing key or SSH keys.\n' +
  'Trusted server host keys, the log and prepared releases stay.\n' +
  'A copy of the settings files is kept beside them, so a reset can be undone by hand.'

export default function SettingsPage(): JSX.Element {
  const { schema, settingsPath, mainPath, logDir, settings } = useApp()
  const project = useApp((s) => s.projects.find((p) => p.file === s.project))
  const working = useApp((s) => Boolean(s.busy) || Boolean(s.allJob) || Object.values(s.runs).some((r) => running(r)))
  const [info, setInfo] = useState<AppInfo | null>(null)
  useEffect(() => {
    window.api.info().then(setInfo)
  }, [])

  const sections = Array.from(new Set(schema.map((s) => s.section))).filter((s) => schema.some((x) => x.section === s && !HIDDEN.includes(x.key)))
  const own = sections.filter((s) => !APP_SECTIONS.includes(s))
  const app = sections.filter((s) => APP_SECTIONS.includes(s))
  return (
    <div className="space-y-5">
      <Card fold="settings/this-project" title={`This project: ${project?.title ?? 'Default'}`} icon={FolderKanban}>
        <p className="text-sm text-ink-300">
          What this project updates and releases lives in its own settings file, a text file with a line explaining each setting.
          <br />
          Edits here are saved there as you type; edits there show here next time.
        </p>
        <div className="mt-4 space-y-2 font-mono text-xs">
          <div className="selectable break-all text-ink-300"><span className="text-ink-400">settings </span>{settingsPath}</div>
        </div>
        <div className="mt-4 flex flex-wrap gap-2">
          <Button icon={FileText} onClick={() => window.api.open(settingsPath)}>Open settings file</Button>
          {project && project.kind !== 'main' && (
            <Button variant="remove" icon={Trash2} disabled={working} onClick={() => removeProject(project)}>Remove this project...</Button>
          )}
        </div>
      </Card>

      <Sections names={own} schema={schema} blocked={torrentSwitches(settings)} />

      <Card fold="settings/deltapatcher" title="DeltaPatcher" icon={Settings2}>
        <p className="text-sm text-ink-300">
          DeltaPatcher's own settings are the same for every project.
          <br />
          They live in <span className="font-mono text-violet-300">deltapatcher.ini</span>, with the Default project's.
        </p>
        <div className="mt-4 space-y-2 font-mono text-xs">
          <div className="selectable break-all text-ink-300"><span className="text-ink-400">settings </span>{mainPath}</div>
          <div className="selectable break-all text-ink-300"><span className="text-ink-400">logs     </span>{logDir}</div>
        </div>
        <div className="mt-4 flex flex-wrap gap-2">
          <Button icon={FileText} onClick={() => window.api.open(mainPath)}>Open settings file</Button>
          <Button icon={FolderOpen} onClick={() => window.api.open(logDir)}>Open log folder</Button>
        </div>
      </Card>

      <Sections names={app} schema={schema} blocked={{ start_with_system: info?.startWithSystem ?? '' }} />

      <Card fold="settings/about" title="About" icon={Info}>
        <div className="flex flex-wrap gap-2">
          <Chip kind="info">DeltaPatcher {info?.version}</Chip>
          <Chip kind="muted">{info?.platform}</Chip>
          <Chip kind="muted">MIT licence</Chip>
        </div>
        <p className="selectable mt-3 break-all font-mono text-xs text-ink-400">engine: {info?.engine}</p>
        <TorrentTest />
      </Card>

      <div className="pt-6">
        <Card fold="settings/reset" title="Reset DeltaPatcher" icon={TriangleAlert} tone="danger" info={RESET}>
          <p className="text-sm text-ink-300">{RESET.split('\n')[0]}</p>
          <div className="mt-4">
            <Button variant="danger" icon={RotateCcw} disabled={working} onClick={resetAll}>Reset DeltaPatcher...</Button>
          </div>
        </Card>
      </div>
    </div>
  )
}
