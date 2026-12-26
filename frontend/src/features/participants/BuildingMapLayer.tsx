import L from 'leaflet'
import { useEffect } from 'react'
import { GeoJSON, MapContainer, TileLayer, useMap } from 'react-leaflet'
import { useTranslation } from 'react-i18next'
import type { BuildingMapTiles } from '../../lib/api/zev'
import { CHART_LOCAL } from '../../lib/chartTokens'
import type { BuildingMapGroup } from './BuildingsMap'

const SWITZERLAND_CENTER: [number, number] = [46.8182, 8.2275]
const DEFAULT_ZOOM = 7
const OSM_CREDIT = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'

function FitToGroups({ groups }: { groups: BuildingMapGroup[] }) {
    const map = useMap()

    useEffect(() => {
        const bounds = L.latLngBounds([])
        for (const group of groups) {
            bounds.extend(L.geoJSON(group.footprint).getBounds())
        }
        map.fitBounds(bounds, { padding: [24, 24], maxZoom: 18 })
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [map, JSON.stringify(groups)])

    return null
}

// Builds the popup content with safe DOM APIs (textContent, never innerHTML)
// since building and participant names are user-entered data.
function bindGroupPopup(group: BuildingMapGroup, labels: { participants: string; none: string }) {
    return (_feature: unknown, layer: L.Layer) => {
        const container = document.createElement('div')
        for (const building of group.buildings) {
            const block = document.createElement('div')
            const heading = document.createElement('strong')
            heading.textContent = building.name
            const addressLine = document.createElement('div')
            addressLine.textContent = building.address
            const people = document.createElement('div')
            people.textContent = building.participants.length > 0
                ? `${labels.participants} ${building.participants.join(', ')}`
                : labels.none
            block.append(heading, addressLine, people)
            container.append(block)
        }
        layer.bindPopup(container)
    }
}

type MapLayerProps = { groups: BuildingMapGroup[]; tiles: BuildingMapTiles }

export default function BuildingMapLayer({ groups, tiles }: MapLayerProps) {
    const { t } = useTranslation()
    const labels = { participants: t('pages.participants.map.popupParticipants'), none: t('pages.participants.map.popupNoParticipants') }

    // Leaflet inserts the attribution as HTML. Only the fixed copyright link may contain markup.
    const credit = tiles.attribution.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
    return (
        <MapContainer
            center={SWITZERLAND_CENTER}
            zoom={DEFAULT_ZOOM}
            scrollWheelZoom={false}
            style={{ height: '100%', width: '100%' }}
        >
            <TileLayer
                url={tiles.url}
                referrerPolicy="origin"
                attribution={credit ? `${credit} | ${OSM_CREDIT}` : OSM_CREDIT}
            />
            <FitToGroups groups={groups} />
            {groups.map((group) => (
                <GeoJSON
                    key={group.buildings.map((building) => building.id).join('-')}
                    data={group.footprint}
                    style={{ color: CHART_LOCAL, weight: 2, fillOpacity: 0.25 }}
                    onEachFeature={bindGroupPopup(group, labels)}
                />
            ))}
        </MapContainer>
    )
}
