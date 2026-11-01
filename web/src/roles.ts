import type { IconName } from './components/Icon'
import type { RoleId } from './state/role'
import type { SheetTab } from './state/selection'

/** The user roles of the Start screen and the shortcuts each one gets (deep links). */
export interface Task {
  title: string
  body: string
  /** A screen to go to, with deep-link parameters. */
  href?: string
  /** Or an asset drawer to open: which asset is chosen from the data, so it fits every scenario. */
  drawer?: { pick: 'top' | 'topPower' | 'otRefusal'; tab: SheetTab }
}

export interface Role {
  id: RoleId
  title: string
  who: string
  goal: string
  icon: IconName
  tasks: Task[]
}

export const ROLES: Role[] = [
  {
    id: 'iccc',
    title: 'ICCC operator',
    who: 'Integrated Command and Control Centre staff',
    goal: 'Watch the city and respond when something looks wrong.',
    icon: 'pulse',
    tasks: [
      {
        title: 'Watch a real attack on the water plant, live',
        body: 'Recorded HAI sensor data streams through the anomaly model; see the water control screen’s risk and the city threat level rise.',
        href: '#/live?source=hai&start=1',
      },
      {
        title: 'See what fails if the control centre is hit',
        body: 'Run the attack simulation on the riskiest control system and watch the outage spread.',
        href: '#/?simulate=default',
      },
      {
        title: 'Open today’s riskiest asset',
        body: 'A one-paragraph brief: why it matters and what to do first.',
        drawer: { pick: 'top', tab: 'overview' },
      },
    ],
  },
  {
    id: 'ciso',
    title: 'City CISO',
    who: 'Head of cyber security for the city or a utility',
    goal: 'Decide what to fix first and defend the budget.',
    icon: 'shield',
    tasks: [
      {
        title: 'Compare the CityRisk plan with patching by CVSS',
        body: 'The same 40 hours of work, two orders of work, and the risk each leaves behind.',
        href: '#/priorities',
      },
      {
        title: 'Run an attack on the riskiest asset',
        body: 'Break-in, 24-hour outage and the fix that would have stopped it.',
        href: '#/?simulate=default',
      },
      {
        title: 'Try your own fixes',
        body: 'Pick any action on any asset or link and see the city-wide effect.',
        href: '#/priorities?focus=try',
      },
    ],
  },
  {
    id: 'ot',
    title: 'Utility OT engineer',
    who: 'Power, water, telecom or transport control-system engineers',
    goal: 'Protect control systems that cannot simply be patched.',
    icon: 'bolt',
    tasks: [
      {
        title: 'Why a control device cannot be patched, and what to do instead',
        body: 'The OT patching rule, and the compensating step the engine recommends.',
        drawer: { pick: 'otRefusal', tab: 'fixes' },
      },
      {
        title: 'Trace the supply lines between sectors',
        body: 'Power feeds water, water and power feed hospitals: see every dependency on the map.',
        href: '#/?layer=supply',
      },
      {
        title: 'Harden a link with multi-factor sign-in or a firewall',
        body: 'Measure what a segmentation change does to city-wide risk.',
        href: '#/priorities?focus=try',
      },
    ],
  },
  {
    id: 'cert',
    title: 'CERT-In / CSIRT handler',
    who: 'Incident responders, including CSIRT-Power',
    goal: 'Report an incident quickly, with the right guidance.',
    icon: 'doc',
    tasks: [
      {
        title: 'Draft an incident report for a power asset',
        body: 'Fields pre-filled from the engine, the reporting clock and the rules that apply.',
        drawer: { pick: 'topPower', tab: 'compliance' },
      },
      {
        title: 'Replay a real attack on the power grid',
        body: 'MSU / ORNL grid measurements through the attack classifier.',
        href: '#/live?source=msu&start=1',
      },
      {
        title: 'Review what was done in this session',
        body: 'Simulations, fixes, replays and setting changes, in order.',
        href: '#/activity',
      },
    ],
  },
  {
    id: 'cdac',
    title: 'C-DAC researcher',
    who: 'Scientists and data scientists checking the method',
    goal: 'Check the evidence and test the assumptions.',
    icon: 'sliders',
    tasks: [
      {
        title: 'Check the models and their quality gates',
        body: 'Held-out metrics for each model and what each one feeds.',
        href: '#/model',
      },
      {
        title: 'Change the assumptions and watch city risk move',
        body: 'Every setting explained, with its default, range and source.',
        href: '#/model?focus=settings',
      },
      {
        title: 'Replay the HAI testbed through the anomaly model',
        body: 'See how model evidence changes the odds of compromise, reading by reading.',
        href: '#/live?source=hai&start=1',
      },
    ],
  },
  {
    id: 'leader',
    title: 'Commissioner or policy maker',
    who: 'Municipal leadership and smart-city mission officials',
    goal: 'Understand the city’s exposure in a minute.',
    icon: 'map',
    tasks: [
      {
        title: 'Watch a city-wide outage unfold',
        body: 'One attack on a control centre, 24 hours of knock-on failures, hospitals included.',
        href: '#/?simulate=default',
      },
      {
        title: 'See how fast a plan brings the risk down',
        body: 'Risk left after each hour of work, against the usual approach.',
        href: '#/priorities',
      },
      {
        title: 'Read the brief on the riskiest asset',
        body: 'Plain English, every number checked against the engine.',
        drawer: { pick: 'top', tab: 'overview' },
      },
    ],
  },
]
