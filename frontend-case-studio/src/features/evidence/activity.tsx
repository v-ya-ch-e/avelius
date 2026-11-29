import {ChevronDown} from "lucide-react";
import type {Stats} from "@/lib/contracts";
import styles from "./activity.module.css";

const outcomes = [
  {key: "ended_by_student", label: "Ended by learner", color: "var(--activity-ended)"},
  {key: "objectives_completed", label: "Ended automatically", color: "var(--activity-automatic)"},
  {key: "in_progress", label: "In progress", color: "var(--activity-progress)"},
  {key: "interrupted", label: "Interrupted", color: "var(--activity-interrupted)"},
  {key: "failed_to_start", label: "Failed to start", color: "var(--activity-failed)"},
] as const;
const count = new Intl.NumberFormat("en");

const coverageColumns = {
  demonstrated: "Demonstrated",
  assessable: "Assessable",
  cannot_assess: "Cannot assess",
  awaiting_or_failed_review: "Awaiting or failed review",
} as const;
const coverageKeys = Object.keys(coverageColumns) as (keyof typeof coverageColumns)[];

export function ActivitySummary({stats}: {stats: Stats}) {
  const total = stats.attempt_count;
  let cumulative = 0;
  const segments = total ? outcomes.flatMap(({key, color}) => {
    if (!stats[key]) return [];
    const start = cumulative / total * 100;
    cumulative += stats[key];
    return `${color} ${start}%, ${color} ${cumulative / total * 100}%`;
  }) : [];

  return <>
    <div className={styles.overview}>
      <div className={styles.chart}>
        <span aria-hidden="true" className={styles.ring} style={segments.length ?
          {backgroundImage: `conic-gradient(${segments.join(", ")})`} : undefined}/>
        <div className={styles.center}>
          <strong>{count.format(total)}</strong>
          <span>Recorded attempts</span>
        </div>
      </div>
      <dl aria-label="Call outcomes" className={styles.legend}>
        {outcomes.map(({key, label, color}) => <div key={key}>
          <dt><span aria-hidden="true" className={styles.swatch} style={{backgroundColor: color}}/>{label}</dt>
          <dd>{count.format(stats[key])}</dd>
        </div>)}
      </dl>
    </div>
    {stats.objectives.length > 0 && <ObjectiveCoverage objectives={stats.objectives}/>}
  </>;
}

function ObjectiveCoverage({objectives}: {objectives: Stats["objectives"]}) {
  return <details className={styles.coverage}>
    <summary>
      Objective coverage
      <ChevronDown aria-hidden="true"/>
    </summary>
    <div className="hidden overflow-x-auto min-[711px]:block">
      <table className="w-full text-left text-sm">
        <caption className="sr-only">Objective coverage</caption>
        <thead><tr>{["Objective", ...Object.values(coverageColumns)].map(label =>
          <th className="px-2 py-1" key={label} scope="col">{label}</th>)}</tr></thead>
        <tbody>{objectives.map(objective => <tr key={objective.objective_id} className="border-t">
          <th scope="row" className="px-2 py-2 font-normal">{objective.label}</th>
          {coverageKeys.map(key => <td className="px-2 py-2" key={key}>{objective[key]}</td>)}
        </tr>)}</tbody>
      </table>
    </div>
    <ul className="space-y-2 min-[711px]:hidden">
      {objectives.map(objective => <li key={objective.objective_id} className="rounded-lg border bg-card p-3 wrap-anywhere">
        <p className="text-sm font-medium">{objective.label}</p>
        <dl className="mt-2 grid grid-cols-2 gap-2 text-sm">
          {coverageKeys.map(key => <div key={key}>
            <dt className="text-muted-foreground">{coverageColumns[key]}</dt><dd>{objective[key]}</dd>
          </div>)}
        </dl>
      </li>)}
    </ul>
  </details>;
}
