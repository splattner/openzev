import { faBuilding, faFilterCircleXmark, faPlus } from '@fortawesome/free-solid-svg-icons'
import { EmptyState } from '../../components/EmptyState'
import { NoMatches } from '../../components/ListFilterFeedback'

type MeteringPointsEmptyStateProps = {
  canCreate: boolean
  hasFilters: boolean
  hasInventory: boolean
  onOpenCreateModal: () => void
  onOpenCreateBuildingModal: () => void
  onClearFilters: () => void
  onShowMatches?: () => void
}

export function MeteringPointsEmptyState({
  canCreate,
  hasFilters,
  hasInventory,
  onOpenCreateModal,
  onOpenCreateBuildingModal,
  onClearFilters,
  onShowMatches,
}: MeteringPointsEmptyStateProps) {
  if (hasInventory) {
    return (
      <NoMatches
        titleKey="pages.meteringPoints.noResults.title"
        descriptionKey="pages.meteringPoints.noResults.description"
        clearLabelKey="pages.meteringPoints.filters.clear"
        onClear={onClearFilters}
        showMatches={onShowMatches && { labelKey: 'pages.meteringPoints.noResults.showMatches', onClick: onShowMatches }}
      />
    )
  }

  // A bookmark can still be filtered after switching to an empty community.
  if (hasFilters) {
    return (
      <EmptyState
        titleKey="pages.meteringPoints.emptyState.title"
        actions={[{ labelKey: 'pages.meteringPoints.filters.clear', onClick: onClearFilters, icon: faFilterCircleXmark, variant: 'secondary' }]}
      />
    )
  }

  return (
    <EmptyState
      titleKey="pages.meteringPoints.emptyState.title"
      descriptionKey={canCreate ? 'pages.meteringPoints.emptyState.description' : undefined}
      actions={canCreate ? [
        { labelKey: 'pages.meteringPoints.emptyState.createAction', onClick: onOpenCreateModal, icon: faPlus },
        { labelKey: 'pages.meteringPoints.buildings.add', onClick: onOpenCreateBuildingModal, icon: faBuilding, variant: 'secondary' },
        { labelKey: 'pages.meteringPoints.emptyState.participantsAction', to: '/participants', variant: 'secondary' },
      ] : []}
    />
  )
}
