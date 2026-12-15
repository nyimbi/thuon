/**
 * Extract the strategy framework catalog (v2) from the sibling
 * strategy-execution-platform (SEP) registry into Thuon's
 * thuon_platform/data/strategy_frameworks.json.
 *
 * Run from the SEP repo so its tsconfig paths (@/...) resolve:
 *   cd ../strategy-execution-platform
 *   ./node_modules/.bin/tsx ../Thuon/scripts/extract_strategy_frameworks.ts
 *
 * SEP_ROOT overrides the default sibling location. The output keeps
 * every v1 field and adds the application layer (steps, questions,
 * data requirements, deliverables, success criteria, mistakes,
 * when-to-recommend triggers, archetype) used by Thuon's strategy
 * engine. Regenerate deliberately; do not hand-edit the JSON.
 */
import { writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const sepRoot =
  process.env.SEP_ROOT || resolve(here, '../../strategy-execution-platform')
const outPath = resolve(here, '../thuon_platform/data/strategy_frameworks.json')

async function main() {
// Dynamic import: the SEP path is only known at runtime.
const registry = await import(
  `${sepRoot}/lib/frameworks/registry.ts`
)
const frameworks = registry.getAllFrameworks()

function strList(v: unknown): string[] {
  return Array.isArray(v) ? v.map((x) => String(x)) : []
}

const rows = frameworks.map((fw: any) => {
  const theory = fw.theory ?? {}
  const app = fw.application ?? {}
  const advisor = fw.aiAdvisorContext ?? {}
  return {
    id: fw.id,
    slug: fw.slug,
    name: fw.name,
    short_name: fw.shortName ?? '',
    description: fw.description ?? '',
    category: fw.category ?? '',
    subcategory: fw.subcategory ?? '',
    purpose: fw.purpose ?? '',
    tags: strList(fw.tags),
    originator: theory.originator ?? '',
    year: theory.yearIntroduced ?? null,
    key_principles: strList(theory.keyPrinciples),
    limitations: strList(theory.limitations),
    best_used_for: strList(theory.bestUsedFor),
    not_suitable_for: strList(theory.notSuitableFor),
    steps: strList(app.stepByStepProcess),
    key_questions: strList(app.keyQuestions),
    data_requirements: strList(app.dataRequirements),
    stakeholders_to_involve: strList(app.stakeholdersToInvolve),
    typical_duration: app.typicalDuration ?? '',
    output_deliverables: strList(app.outputDeliverables),
    success_criteria: strList(app.successCriteria),
    common_mistakes: strList(app.commonMistakes),
    when_to_recommend: strList(advisor.whenToRecommend),
    questions_trigger: strList(advisor.questionsTrigger),
    archetype: fw.archetype ?? '',
    tier: fw.tier ?? '',
    is_core: Boolean(fw.isCore),
  }
})

const payload = {
  catalog_version: 2,
  provenance: {
    source: 'strategy-execution-platform/lib/frameworks/registry.ts',
    generated_at: new Date().toISOString(),
    framework_count: rows.length,
  },
  frameworks: rows,
}
writeFileSync(outPath, JSON.stringify(payload, null, 1) + '\n')
console.log(`wrote ${rows.length} frameworks to ${outPath}`)
}

main().catch((err) => {
  console.error(err)
  process.exit(1)
})
