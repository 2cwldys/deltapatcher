// The README's file check picture, docs/images/file-check.png: a release's files run through an hourglass, the bugs stay
// caught in the top and the clean files come out. Drawn here as SVG, in the app's colours.
//
//   node tools/filecheck_picture/make.mjs [--out DIR] [--browser PATH]
//
// It needs what tools/features/make.mjs needs (npm ci in tools/readme_preview; Edge, Chrome or Chromium on this computer),
// and like it takes the picture at twice the README's width with a clear background.

import { existsSync, mkdirSync, mkdtempSync, rmSync } from 'node:fs'
import { createRequire } from 'node:module'
import { tmpdir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..')
const RED = '#ff7b72', TEAL = '#3fd1bd', AMBER = '#f7c06f', MUTED = '#93a1b5', TEXT = '#f0f4f8', PANEL = '#131a24', LINE = '#222c3b'

// an angry bug, about 60 wide, its middle at x, y
function bug(x, y, turn, size = 1) {
  const legs = [-15, 1, 17].map((at, i) => [-1, 1].map((s) =>
    `<path d="M${s * 17} ${at} l${s * 11} ${[-8, 0, 7][i]} l${s * 6} ${[-7, 6, 9][i]}"/>`).join('')).join('')
  return `<g transform="translate(${x} ${y}) rotate(${turn}) scale(${size})" stroke-linecap="round" stroke-linejoin="round">
    <g fill="none" stroke="#b8423d" stroke-width="4">${legs}<path d="M-8 -29 q-3 -12 -13 -13"/><path d="M8 -29 q3 -12 13 -13"/></g>
    <circle cx="-21" cy="-42" r="3" fill="${RED}"/><circle cx="21" cy="-42" r="3" fill="${RED}"/>
    <ellipse cy="7" rx="21" ry="25" fill="${RED}"/>
    <path d="M0 -6 V32" stroke="#b8423d" stroke-width="3"/>
    <g fill="#8f2f2c"><circle cx="-10" cy="7" r="4"/><circle cx="10" cy="7" r="4"/><circle cx="-8" cy="20" r="3"/><circle cx="8" cy="20" r="3"/></g>
    <path d="M-19 -9 a19 21 0 0 1 38 0 q-19 9 -38 0z" fill="#c94f49"/>
    <g fill="#fff"><circle cx="-8" cy="-16" r="5.5"/><circle cx="8" cy="-16" r="5.5"/></g>
    <g fill="#2a0d0c"><circle cx="-6.4" cy="-15" r="2.5"/><circle cx="6.4" cy="-15" r="2.5"/></g>
    <g stroke="#2a0d0c" stroke-width="3.4"><path d="M-15 -24 L-3 -18"/><path d="M15 -24 L3 -18"/></g>
    <path d="M-7 -5.5 l3 -3 l3 3 l3 -3 l3 3 l2 -2" fill="none" stroke="#2a0d0c" stroke-width="2"/>
  </g>`
}

// a sheet of paper, its middle at x, y; good: with a tick
function file(x, y, turn, good) {
  const c = good ? TEAL : '#8593a8'
  return `<g transform="translate(${x} ${y}) rotate(${turn})" stroke-linecap="round" stroke-linejoin="round">
    <path d="M-15 -20 h20 l11 11 v29 h-31z" fill="${good ? '#123a3a' : '#263142'}" stroke="${c}" stroke-width="2.4"/>
    <path d="M5 -20 v11 h11" fill="none" stroke="${c}" stroke-width="2.4"/>
    ${good ? `<path d="M-7 5 l5 6 l10 -12" fill="none" stroke="${c}" stroke-width="3.4"/>` : `<path d="M-7 0 h15 M-7 8 h15" stroke="${c}" stroke-width="2.4"/>`}
  </g>`
}

const words = (x, y, colour, name, lines) => `<text x="${x}" y="${y}" fill="${colour}" font-size="19" font-weight="700">${name}</text>` +
  lines.map((l, i) => `<text x="${x}" y="${y + 25 + i * 20}" fill="${MUTED}" font-size="14.5">${l}</text>`).join('')

const GLASS = 'M342 62 C342 142 366 166 424 196 C432 201 432 209 424 214 C366 244 342 268 342 348 H538 C538 268 514 244 456 214 C448 209 448 201 456 196 C514 166 538 142 538 62 Z'

function picture() {
  const grains = [[440, 206], [437, 222], [443, 236], [439, 252]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r="2.6" fill="${AMBER}"/>`).join('')
  return `<svg xmlns="http://www.w3.org/2000/svg" width="880" height="410" viewBox="0 0 880 410" font-family="'Segoe UI', Inter, system-ui, sans-serif">
    <rect x="2" y="2" width="876" height="406" rx="16" fill="${PANEL}" stroke="${LINE}"/>
    <defs><linearGradient id="top" x2="0" y2="1"><stop stop-color="${RED}" stop-opacity=".2"/><stop offset="1" stop-color="${RED}" stop-opacity=".05"/></linearGradient>
      <linearGradient id="low" x2="0" y2="1"><stop stop-color="${TEAL}" stop-opacity=".04"/><stop offset="1" stop-color="${TEAL}" stop-opacity=".24"/></linearGradient>
      <clipPath id="upper"><rect x="330" y="50" width="220" height="155"/></clipPath><clipPath id="lower"><rect x="330" y="205" width="220" height="155"/></clipPath></defs>
    <path d="${GLASS}" fill="url(#top)" clip-path="url(#upper)"/><path d="${GLASS}" fill="url(#low)" clip-path="url(#lower)"/>
    ${bug(388, 112, -16, 0.86)}${bug(488, 108, 14, 0.92)}${bug(438, 142, 4, 0.78)}
    ${grains}
    ${file(385, 312, -12, true)}${file(440, 302, 3, true)}${file(495, 313, 13, true)}
    <path d="${GLASS}" fill="none" stroke="#b4c0d1" stroke-width="4" stroke-linejoin="round"/>
    <path d="M358 84 C360 128 376 152 404 170" fill="none" stroke="#fff" stroke-opacity=".35" stroke-width="4" stroke-linecap="round"/>
    <g fill="#3a2f22" stroke="${AMBER}" stroke-width="3"><rect x="322" y="40" width="236" height="22" rx="9"/><rect x="322" y="348" width="236" height="22" rx="9"/></g>
    ${words(40, 104, TEXT, 'New and changed files', ['of a release, on both ends:', 'before it is published, and', 'before a player installs it'])}
    <g>${file(62, 214, -9)}${file(108, 208, 5)}${file(154, 215, -3)}</g>
    <path d="M196 208 C250 208 262 124 306 112 m-13 -9 l14 9 l-9 14" fill="none" stroke="#5b6a80" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="none"/>
    ${words(602, 104, RED, 'Caught', ['disguised programs, damaged', 'models and maps, and whatever', 'ClamAV knows as malware'])}
    ${words(602, 300, TEAL, 'Through', ['only then are they published,', 'or put in the game folder'])}
  </svg>`
}

function options(argv) {
  const o = { out: join(ROOT, 'docs', 'images'), browser: '' }
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === '--out') o.out = resolve(argv[++i])
    else if (argv[i] === '--browser') o.browser = resolve(argv[++i])
    else {
      console.log('node tools/filecheck_picture/make.mjs [--out DIR] [--browser PATH]')
      process.exit(/^(-h|--help)$/.test(argv[i]) ? 0 : 2)
    }
  }
  return o
}

function browserPath() {
  const env = process.env
  return [
    ...[env['ProgramFiles(x86)'], env.ProgramFiles].filter(Boolean).map((d) => join(d, 'Microsoft', 'Edge', 'Application', 'msedge.exe')),
    ...[env.ProgramFiles, env.LOCALAPPDATA].filter(Boolean).map((d) => join(d, 'Google', 'Chrome', 'Application', 'chrome.exe')),
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
    '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser', '/usr/bin/microsoft-edge'
  ].find((p) => existsSync(p))
}

const o = options(process.argv.slice(2))
const executablePath = o.browser || browserPath()
if (!executablePath) throw new Error('no Edge, Chrome or Chromium found: --browser names one')
const mod = createRequire(join(ROOT, 'tools', 'readme_preview', 'package.json'))('puppeteer-core')
mkdirSync(o.out, { recursive: true })
const userDataDir = mkdtempSync(join(tmpdir(), 'dp-file-check-'))
const browser = await (mod.default || mod).launch({ executablePath, headless: true, userDataDir })
try {
  const tab = await browser.newPage()
  await tab.setViewport({ width: 900, height: 440, deviceScaleFactor: 2 })
  await tab.setContent('<!doctype html><meta charset="utf-8"><style>html,body{margin:0;background:transparent}svg{display:block}</style>' + picture())
  const path = join(o.out, 'file-check.png')
  await (await tab.$('svg')).screenshot({ path, omitBackground: true })
  console.log(path)
} finally {
  await browser.close()
  rmSync(userDataDir, { recursive: true, force: true })
}
