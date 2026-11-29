export const scenarioSections = ["brief", "patient", "facts", "assessment", "preview"] as const
export type ScenarioSection = (typeof scenarioSections)[number]
export type ScenarioLocation = { section: ScenarioSection; stepId?: string }

export const defaultConversationTask = "Begin a conversation with the assigned patient."
