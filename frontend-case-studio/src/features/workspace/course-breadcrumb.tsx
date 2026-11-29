import { Fragment } from "react"
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@/components/ui/breadcrumb"
import { WorkspaceLink, type NavigationGuard } from "./shared"

export type CourseCrumb = { label: string; href?: string }

export function CourseBreadcrumb({ items, allowNavigation, ariaLabel = "Course navigation" }: {
  items: CourseCrumb[]
  allowNavigation?: NavigationGuard
  ariaLabel?: string
}) {
  return (
    <Breadcrumb aria-label={ariaLabel} className="min-w-0">
      <BreadcrumbList>
        {items.map(({ label, href }, index) => (
          <Fragment key={href ?? index}>
            {index > 0 && <BreadcrumbSeparator />}
            <BreadcrumbItem className="min-w-0 max-w-full wrap-anywhere">
              {href ? (
                <BreadcrumbLink asChild className="font-medium underline-offset-4 hover:underline">
                  <WorkspaceLink href={href} allowNavigation={allowNavigation}>{label}</WorkspaceLink>
                </BreadcrumbLink>
              ) : <BreadcrumbPage>{label}</BreadcrumbPage>}
            </BreadcrumbItem>
          </Fragment>
        ))}
      </BreadcrumbList>
    </Breadcrumb>
  )
}
