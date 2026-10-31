/**
 * Plain-language names for the engine's settings. The API's own notes are developer notes (spec
 * section numbers, defect IDs), so the panel shows these instead and keeps the raw key small
 * underneath for anyone who wants it. Every setting a viewer can change has an entry; the test in
 * assumptionLabels.test.ts fails if the API adds one without a label (defects D-622).
 */
const LABELS: Record<string, string> = {
  // Chance an attacker uses a flaw
  kev_floor: 'Lowest chance an attacker uses a flaw on the CISA exploited list',
  kev_ransomware_floor: 'The same, when ransomware groups are known to use it',
  'weakness_floor.default_creds': 'Lowest chance of a break-in where factory passwords are left',
  'weakness_floor.snmp_misconfig':
    'Lowest chance of a break-in through a misconfigured network-management service',
  'weakness_floor.remote_access_unrestricted':
    'Lowest chance of a break-in where remote access is open to anyone',
  'weakness_floor.shared_vendor_creds':
    'Lowest chance of a break-in where a login is shared with a vendor',
  edr_factor:
    'How much security software lowers the chance of a break-in (the chance is multiplied by this)',
  // Where an attack starts and how it spreads
  'entry_weight.internet': 'Chance an attacker tries to get in: internet-facing assets',
  'entry_weight.vendor': 'Chance an attacker tries to get in: assets a vendor connects to',
  'entry_weight.corp_it': 'Chance an attacker tries to get in: office IT assets',
  'entry_weight.ot': 'Chance an attacker tries to get in directly: control systems',
  'seg_base.flat': 'Chance of crossing a link on a flat network',
  'seg_base.vlan': 'Chance of crossing a link between separated network segments',
  'seg_base.firewalled': 'Chance of crossing a link behind a firewall',
  'seg_base.unidirectional': 'Chance of crossing a one-way link',
  mfa_factor: 'How much two-step sign-in lowers the chance of crossing a link',
  monitored_factor: 'How much monitoring lowers the chance of crossing a link',
  // What a loss is worth
  life_safety_multiplier: 'Extra weight for services that protect life (hospitals, water)',
  icu_weight: 'Harm counted for each intensive-care bed-hour lost',
  econ_weight: 'Harm counted for each transaction-hour lost',
  // Evidence from recorded sensor data
  'lr_clip.0': 'Most one moment of sensor data can lower the odds of an attack',
  'lr_clip.1': 'Most one moment of sensor data can raise the odds of an attack',
  // How wide the likely range is
  'uncertainty.beta_concentration': 'How tightly the likely range hugs each estimate',
  'uncertainty.backup_jitter.0':
    'Shortest backup time tried when drawing the likely range (as a multiple)',
  'uncertainty.backup_jitter.1':
    'Longest backup time tried when drawing the likely range (as a multiple)',
  // The fix plan and its rules
  'planner.budget_hours': 'Hours of fixing work the plan may use',
  'planner.ot_patch_window_max_days':
    'Longest patch window (days) at which a control device is still patched',
  'urgency_bands.h24': 'Share of assets marked "fix within 24 hours"',
  'urgency_bands.d7': 'Share of assets marked "fix within 7 days"',
  'threat_level_ratios.elevated':
    'City risk, against no attack evidence, at which the threat level is Elevated',
  'threat_level_ratios.high':
    'City risk, against no attack evidence, at which the threat level is High',
  // Fixed settings (shown under "all settings")
  seed: 'Random seed: the same seed always gives the same results',
  horizon_hours: 'How many hours ahead losses are counted',
  cascade_step_hours: 'Time step of the outage simulation (hours)',
  mc_trials: 'Simulated attacks per estimate',
  mc_trials_report: 'Simulated attacks per estimate in report mode',
  max_hops: 'Longest attack route considered (steps)',
  lr_bins: 'Number of bands the sensor evidence is sorted into',
  'uncertainty.outer_draws': 'Times the likely range is re-estimated',
  'uncertainty.inner_trials': 'Simulated attacks in each re-estimate',
  'planner.candidate_cap': 'Most fixes the plan considers',
  lr_window_ticks: 'Sensor readings averaged for the evidence (readings)',
}

const humanise = (key: string) => {
  const t = key.replace(/[._]/g, ' ')
  return t.charAt(0).toUpperCase() + t.slice(1)
}

/** A sentence a first-time viewer can read for a setting; falls back to its key in words. */
export const assumptionLabel = (key: string): string => LABELS[key] ?? humanise(key)

export const hasAssumptionLabel = (key: string): boolean => key in LABELS
