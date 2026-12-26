import { useEffect, useState } from 'react'
import { ArrowUpCircle, BookOpen, Boxes, Bug, RefreshCw, Rocket, ShieldCheck, SlidersHorizontal, LucideIcon } from 'lucide-react'
import { Page, useApp, waitingCount } from '../store/app'
import { clamUpdate } from '../store/clamav'
import { fromTo } from '../store/updateFrom'
import { REPO_URL } from '@shared/project'
import ProjectPicker from './ProjectPicker'
import { ForceStopBox } from './ForceStop'

const LINKS: { page: Page; label: string; hint: string; Icon: LucideIcon }[] = [
  { page: 'projects', label: 'Projects', hint: 'Every game, mod or server', Icon: Boxes },
  { page: 'update', label: 'Update', hint: "The picked project's folder", Icon: RefreshCw },
  { page: 'release', label: 'Release', hint: 'Send players a new version', Icon: Rocket },
  { page: 'settings', label: 'Settings', hint: 'deltapatcher.ini', Icon: SlidersHorizontal }
]

// something newer is out: what, from which version to which, and a press gets it
function UpdateBox(props: { label: string; line: string; title: string; Icon: LucideIcon; disabled: boolean; onClick: () => void }): JSX.Element {
  return (
    <button
      type="button"
      disabled={props.disabled}
      onClick={props.onClick}
      title={props.title}
      className="flex items-center gap-3 rounded-lg border border-blob/40 bg-blob/10 px-3 py-2.5 text-left text-blob-light transition-colors hover:bg-blob/20 disabled:opacity-50"
    >
      <props.Icon size={17} className="shrink-0" />
      <span>
        <span className="block text-sm font-medium">{props.label}</span>
        <span className="block font-mono text-[11px] text-ink-300">{props.line}</span>
      </span>
    </button>
  )
}

export default function Sidebar(): JSX.Element {
  const page = useApp((s) => s.page)
  const setPage = useApp((s) => s.setPage)
  const appUpdate = useApp((s) => s.appUpdate)
  const installAppUpdate = useApp((s) => s.installAppUpdate)
  const clamHere = useApp((s) => s.clam)
  const clamDoing = useApp((s) => s.clamDoing)
  const settings = useApp((s) => s.settings)
  const clam = clamUpdate(clamHere, settings)
  const busy = useApp((s) => s.busy)
  const stopped = useApp((s) => s.stopped)
  // the welcome screen is shown instead of a page: no page is marked as the one shown
  const welcome = useApp((s) => s.welcome)
  // the projects the last check found an update for
  const waiting = useApp(waitingCount)
  const [version, setVersion] = useState('')
  useEffect(() => {
    window.api.info().then((i) => setVersion(i.version))
  }, [])

  const link = ({ page: p, label, hint, Icon }: (typeof LINKS)[number]): JSX.Element => {
    const on = !welcome && p === page
    return (
      <button
        key={p}
        type="button"
        onClick={() => setPage(p)}
        className={`group flex items-center gap-3 rounded-lg px-3 py-2.5 text-left transition-colors ${
          on ? 'bg-delta/15 text-slate-100 ring-1 ring-delta/30' : 'text-ink-300 hover:bg-ink-800 hover:text-slate-100'
        }`}
      >
        <Icon size={17} className={on ? 'text-delta' : 'text-ink-400 group-hover:text-ink-300'} />
        <span className="min-w-0 flex-1">
          <span className="block text-sm font-medium">{label}</span>
          <span className="block text-[11px] text-ink-400">{hint}</span>
        </span>
        {p === 'projects' && waiting > 0 && (
          <span title={`${waiting} ${waiting === 1 ? 'project has' : 'projects have'} an update`}
            className="shrink-0 rounded-full bg-blob px-1.5 text-[11px] font-semibold leading-5 tabular-nums text-ink-950">
            {waiting}
          </span>
        )}
      </button>
    )
  }

  // Projects (every project), then the picker (which one), then the pages for the picked project. The top
  // scrolls only in a window too short for everything; the bottom, with Force stop, is always on screen.
  return (
    <aside className="flex w-60 shrink-0 flex-col border-r border-ink-700/80 bg-ink-900/95">
      <div className="min-h-0 flex-1 overflow-y-auto pb-3">
        <div className="flex items-center gap-3 px-5 pb-6 pt-6">
          <img src="./logo.png" alt="" className="h-10 w-10 drop-shadow-lg" draggable={false} />
          <div>
            <div className="text-[15px] font-semibold leading-tight tracking-tight">Delta Patcher</div>
            <div className="text-[11px] text-ink-400">SHA-256 delta patching</div>
          </div>
        </div>
        <nav className="flex flex-col gap-1 px-3 pb-3">{LINKS.filter((l) => l.page === 'projects').map(link)}</nav>
        <ProjectPicker />
        <nav className="flex flex-col gap-1 px-3">{LINKS.filter((l) => l.page !== 'projects').map(link)}</nav>
        <div className="mt-4 flex flex-col gap-2 px-3">
          {appUpdate && (
            <UpdateBox label="Update DeltaPatcher" line={fromTo(appUpdate).join(' \u2192 ')} Icon={ArrowUpCircle}
              disabled={Boolean(busy || clamDoing) || stopped} onClick={installAppUpdate}
              title={stopped ? 'Lift the force stop first' : clamDoing ? 'ClamAV is being fetched: a moment' : `DeltaPatcher ${appUpdate.latest} is out`} />
          )}
          {clam && (
            <UpdateBox label={clamDoing ? 'Updating ClamAV...' : 'Update ClamAV'} line={`${clam.from} \u2192 ${clam.to}`} Icon={ShieldCheck}
              disabled={Boolean(busy || clamDoing) || stopped} onClick={() => void useApp.getState().clamAct('install')}
              title={stopped ? 'Lift the force stop first' : `ClamAV ${clam.to} is out: the scanner of the file check`} />
          )}
        </div>
      </div>
      <div className="shrink-0 px-5 pb-5">
        <ForceStopBox />
        <div className="rounded-lg border border-ink-700 bg-ink-850 px-3 py-2.5 text-[11px] leading-relaxed text-ink-400">
          Every file is checked against its <span className="text-blob">SHA-256</span> before it is used.
        </div>
        <a
          href={`${REPO_URL}/wiki`}
          target="_blank"
          rel="noreferrer"
          className="mt-3 flex items-center gap-2 rounded-lg px-1 py-1.5 text-xs text-ink-300 hover:text-slate-100"
        >
          <BookOpen size={14} className="text-delta-light" />
          Read the wiki
        </a>
        <a
          href={`${REPO_URL}/issues/new`}
          target="_blank"
          rel="noreferrer"
          className="flex items-center gap-2 rounded-lg px-1 py-1.5 text-xs text-ink-300 hover:text-slate-100"
        >
          <Bug size={14} className="text-blob-light" />
          Report an issue
        </a>
        <div className="mt-1 px-1 font-mono text-[11px] tracking-wider text-ink-400">{version ? `v${version}` : ''}</div>
      </div>
    </aside>
  )
}
