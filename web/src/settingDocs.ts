/**
 * What each engine setting means, for the Model screen. Labels and explanations are written for
 * the scientists who tune the model; the API adds the value, default, range and the note from
 * config/assumptions.yaml. Keys missing here fall back to the API's own note.
 */

export type Effect = 'more' | 'less' | 'plan' | 'alert'

export interface SettingDoc {
  label: string
  what: string
  effect: Effect
}

export interface SettingGroup {
  id: string
  title: string
  stage: string
  hint: string
  keys: Record<string, SettingDoc>
}

export const EFFECT_TEXT: Record<Effect, string> = {
  more: 'Higher raises city risk',
  less: 'Higher lowers city risk',
  plan: 'Changes the plan, not the risk',
  alert: 'Changes when alerts fire',
}

export const GROUPS: SettingGroup[] = [
  {
    id: 'likelihood',
    title: 'How likely an attack succeeds',
    stage: 'Chance of compromise',
    hint: 'Minimum chances for known weaknesses, and how much endpoint protection helps.',
    keys: {
      kev_floor: {
        label: 'Flaw on the CISA exploited list',
        what: 'Lowest chance used for a CVE that CISA lists as exploited in the wild, when its exploit score (EPSS) or the model says less.',
        effect: 'more',
      },
      kev_ransomware_floor: {
        label: 'Exploited flaw used by ransomware',
        what: 'The same floor for listed flaws that ransomware groups are known to use.',
        effect: 'more',
      },
      'weakness_floor.default_creds': {
        label: 'Default admin password',
        what: 'Lowest chance an asset still using its factory password is taken over.',
        effect: 'more',
      },
      'weakness_floor.snmp_misconfig': {
        label: 'Network management left open',
        what: 'Lowest chance for an asset whose SNMP management interface is exposed or uses default strings.',
        effect: 'more',
      },
      'weakness_floor.remote_access_unrestricted': {
        label: 'Open remote access',
        what: 'Lowest chance for an asset reachable by remote-access tools with no restriction.',
        effect: 'more',
      },
      'weakness_floor.shared_vendor_creds': {
        label: 'Shared vendor login',
        what: 'Lowest chance for an asset where a vendor uses one login across sites.',
        effect: 'more',
      },
      edr_factor: {
        label: 'Chance left with endpoint protection',
        what: 'Multiplier on an asset’s chance when it runs endpoint detection and response. 1 means EDR does not help; lower means it helps more.',
        effect: 'more',
      },
    },
  },
  {
    id: 'entry',
    title: 'Where attackers can start',
    stage: 'Reach',
    hint: 'Chance an attacker can even attempt an asset directly, by how exposed it is.',
    keys: {
      'entry_weight.internet': {
        label: 'Exposed to the internet',
        what: 'Chance an internet-facing asset is attempted directly in a simulated attack.',
        effect: 'more',
      },
      'entry_weight.vendor': {
        label: 'Open to outside vendors',
        what: 'Chance an asset reachable through vendor remote access is attempted directly.',
        effect: 'more',
      },
      'entry_weight.corp_it': {
        label: 'Inside the IT network',
        what: 'Chance an internal IT asset is the first foothold (phishing, insiders).',
        effect: 'more',
      },
      'entry_weight.ot': {
        label: 'Inside the control network',
        what: 'Chance a control-network asset is the first foothold. 0 means attackers must move in from IT.',
        effect: 'more',
      },
    },
  },
  {
    id: 'spread',
    title: 'How far an attack spreads',
    stage: 'Reach',
    hint: 'Chance of crossing a network link, by how the link is protected.',
    keys: {
      'seg_base.flat': {
        label: 'Flat link (no segmentation)',
        what: 'Chance of moving across a link with no segmentation between the two assets.',
        effect: 'more',
      },
      'seg_base.vlan': {
        label: 'Separate network segment',
        what: 'Chance of crossing a link between VLAN-separated segments.',
        effect: 'more',
      },
      'seg_base.firewalled': {
        label: 'Firewall on the link',
        what: 'Chance of crossing a firewalled link.',
        effect: 'more',
      },
      'seg_base.unidirectional': {
        label: 'One-way gateway',
        what: 'Chance of crossing a data diode. 0 means it cannot be crossed against the flow.',
        effect: 'more',
      },
      mfa_factor: {
        label: 'Chance left with multi-factor sign-in',
        what: 'Multiplier on a link’s crossing chance when it requires multi-factor authentication.',
        effect: 'more',
      },
      monitored_factor: {
        label: 'Chance left when the link is monitored',
        what: 'Multiplier when the link is logged and watched, so an intrusion is more likely to be caught.',
        effect: 'more',
      },
    },
  },
  {
    id: 'impact',
    title: 'How losses are counted',
    stage: 'Impact',
    hint: 'Weights that turn lost services into person-hours of essential service (PHE).',
    keys: {
      life_safety_multiplier: {
        label: 'Extra weight for life-safety services',
        what: 'Loss per hour = people served × (1 + this × the service’s life-safety level, 0 to 3).',
        effect: 'more',
      },
      icu_weight: {
        label: 'Person-hours per ICU bed-hour',
        what: 'How many person-hours one lost intensive-care bed-hour counts for.',
        effect: 'more',
      },
      econ_weight: {
        label: 'Person-hours per transaction-hour',
        what: 'How many person-hours one hour of lost payment or meter transactions counts for.',
        effect: 'more',
      },
    },
  },
  {
    id: 'planning',
    title: 'Planning and alerts',
    stage: 'Decisions',
    hint: 'The work budget, the OT patching rule and when the threat level rises.',
    keys: {
      'planner.budget_hours': {
        label: 'Hours of work in the plan',
        what: 'How many hours of fixing work the plan may schedule.',
        effect: 'plan',
      },
      'planner.ot_patch_window_max_days': {
        label: 'Longest patch window for control devices (days)',
        what: 'Control devices that can only be patched in a longer maintenance window are not patched in the plan; it compensates with segmentation or monitoring.',
        effect: 'plan',
      },
      'urgency_bands.h24': {
        label: 'Share of assets to fix within 24 h',
        what: 'The top share of assets by risk removed that are marked “fix within 24 hours”.',
        effect: 'plan',
      },
      'urgency_bands.d7': {
        label: 'Share of assets to fix within 7 days',
        what: 'The next share marked “fix within 7 days”.',
        effect: 'plan',
      },
      'threat_level_ratios.elevated': {
        label: 'Risk above normal that means elevated',
        what: 'City risk divided by its no-evidence baseline at which the threat level becomes Elevated.',
        effect: 'alert',
      },
      'threat_level_ratios.high': {
        label: 'Risk above normal that means high',
        what: 'The ratio at which the threat level becomes High.',
        effect: 'alert',
      },
    },
  },
]

/** Engine settings that size or seed the computation (read-only through the API). */
export const ENGINE_LABEL: Record<string, string> = {
  seed: 'Random seed (same seed, identical results)',
  horizon_hours: 'Outage horizon (hours)',
  cascade_step_hours: 'Outage time step (hours)',
  mc_trials: 'Simulated attacks per run',
  mc_trials_report: 'Simulated attacks in report mode',
  max_hops: 'Longest attack path (hops)',
  lr_bins: 'Evidence table bins',
  'lr_clip.0': 'Smallest evidence multiplier',
  'lr_clip.1': 'Largest evidence multiplier',
  'uncertainty.outer_draws': 'Uncertainty: outer draws',
  'uncertainty.inner_trials': 'Uncertainty: attacks per draw',
  'uncertainty.beta_concentration': 'Uncertainty: spread of chances (Beta concentration)',
  'uncertainty.backup_jitter.0': 'Uncertainty: shortest backup factor',
  'uncertainty.backup_jitter.1': 'Uncertainty: longest backup factor',
  'planner.candidate_cap': 'Plan: candidate fixes considered',
  lr_window_ticks: 'Evidence window (readings)',
}
