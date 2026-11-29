import { CourseBreadcrumb } from "@/features/workspace/course-breadcrumb"
import { WorkspaceLoadingPage } from "../workspace-loading"

export default function Loading() {
  return <WorkspaceLoadingPage message="Loading characters…" layout="cards"
    breadcrumbs={<CourseBreadcrumb ariaLabel="Character navigation" items={[{ label: "Characters" }]} />} />
}
