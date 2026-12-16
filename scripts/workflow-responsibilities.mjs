// The table is packaged with feature-flow. Delegates receive only their operating limits.
export const phaseSkills = [
  'feature-delta', 'feature-prototyper', 'feature-implementer', 'feature-validator', 'feature-visual-validator',
];

const operations = [
  ['Select work', 'Orchestrator', 'Board assigns the item'],
  ['Choose depth, coordinate roles and resolve blockers', 'Orchestrator', 'Orchestrator for the assigned item'],
  ['Write the delta and plan, prototype, implement, run phase checks', 'Assigned role', 'Assigned role'],
  ['Request and record approvals', 'Orchestrator', 'Board on orchestrator request'],
  ['Run required baseline `## Setup` or explicitly approved installs', 'Orchestrator', 'Orchestrator within board permissions'],
  ['Prepare and retire shared services', 'Orchestrator for session-owned services', 'Board for managed services'],
  ['Clean up temporary test processes', 'Role that started them', 'Role that started them'],
  ['Apply close, commit, integrate and publish under project policy', 'Orchestrator', 'Board'],
];

export function responsibilities(name) {
  if (name === 'feature-flow') {
    return ['| Operation | In session | On the board |', '|---|---|---|',
      ...operations.map(row => '| ' + row.join(' | ') + ' |')].join('\n');
  }
  const delegated = 'When delegated, return changes, evidence and questions to the orchestrator. Delegates must not write to Git, close a feature, install or download software, run `## Setup`, or manage shared services. Route preparation requests to the orchestrator.';
  if (!phaseSkills.includes(name)) return delegated;
  return delegated + ' Run your phase checks using the prepared environment and clean up only your own temporary processes. Never improvise a missing tool. When delegated, report missing prerequisites as a blocker, including the affected checks, observed failure, required remedy if known and condition for resuming. Even on retry, delegates must leave `gate --preflight`, `integration-ensure` and `integration-stop` to the environment owner. When invoked directly outside the board, you may run required project-local `## Setup` commands already authorized at the task baseline. For other installs or downloads, report the exact command and obtain explicit permission first. Respect project and host permissions. Leave pre-existing services running. Standalone work never authorizes early publication.';
}
