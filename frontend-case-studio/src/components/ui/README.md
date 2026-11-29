# Studio primitives

The checked-in shadcn components use Radix semantics and the theme in src/app/globals.css. Compose SheetHeader, SheetBody and SheetFooter inside SheetContent for a right-hand editor with a scrollable body. SidebarTrigger accepts the ID and expansion state of its controlled region.

Use `SelectField` for a labelled, single-choice drop-down and Radix `DropdownMenu` for actions. Link the field label to its trigger ID. SelectField keeps keyboard navigation, long labels, an explicit empty option and the popover within the viewport.
