import { ButtonLink, SectionLabel } from '../components/ui'

export function NotFoundPage() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-paper px-6">
      <div className="max-w-md border border-line bg-surface p-8">
        <SectionLabel>404</SectionLabel>
        <h1 className="mt-3 font-display text-4xl tracking-tight">This desk is not here.</h1>
        <p className="mt-3 text-sm leading-6 text-muted">
          The link does not point to a view in the current workspace.
        </p>
        <div className="mt-6">
          <ButtonLink to="/">Return to the desk</ButtonLink>
        </div>
      </div>
    </div>
  )
}
