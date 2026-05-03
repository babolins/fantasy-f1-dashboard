import { useState } from 'react'
import type { AssetAnalytics } from '../types/api'
import { SignalBadge } from './SignalBadge'

type TargetSortKey = 'name' | 'price' | 'poor' | 'good' | 'great' | 'signal'
type SortDir = 'asc' | 'desc'

const SIGNAL_ORDER: Record<string, number> = { Hold: 3, Neutral: 2, Watch: 1, 'Sell Warning': 0 }

interface Props {
  assets: AssetAnalytics[]
  loading: boolean
  error: string | null
}

function formatTarget(pts: number): string {
  if (pts === 0) return 'Locked \u2713'
  return pts.toFixed(1)
}

function formatPrice(price: number, estimated: boolean): string {
  const base = `$${price.toFixed(1)}M`
  return estimated ? `~${base}` : base
}

function sortAssets(assets: AssetAnalytics[], key: TargetSortKey, dir: SortDir): AssetAnalytics[] {
  const factor = dir === 'asc' ? 1 : -1
  return [...assets].sort((a, b) => {
    const at = a.next_targets!
    const bt = b.next_targets!
    let cmp = 0
    switch (key) {
      case 'name':   cmp = a.entity_name.localeCompare(b.entity_name); break
      case 'price':  cmp = at.price_million - bt.price_million; break
      case 'poor':   cmp = at.points_for_poor - bt.points_for_poor; break
      case 'good':   cmp = at.points_for_good - bt.points_for_good; break
      case 'great':  cmp = at.points_for_great - bt.points_for_great; break
      case 'signal': cmp = (SIGNAL_ORDER[a.signal ?? ''] ?? -1) - (SIGNAL_ORDER[b.signal ?? ''] ?? -1); break
    }
    return cmp * factor
  })
}

function SortTh({
  label, title: titleAttr, sortKey, active, dir, onSort, entityType,
}: {
  label: string
  title?: string
  sortKey: TargetSortKey
  active: boolean
  dir: SortDir
  onSort: (entityType: 'driver' | 'constructor', k: TargetSortKey) => void
  entityType: 'driver' | 'constructor'
}) {
  const indicator = active ? (dir === 'desc' ? ' \u25bc' : ' \u25b2') : ''
  return (
    <th
      className={`sortable${active ? ' sortable--active' : ''}`}
      onClick={() => onSort(entityType, sortKey)}
      title={titleAttr ?? `Sort by ${label}`}
    >
      {label}{indicator}
    </th>
  )
}

export function TargetsView({ assets, loading, error }: Props) {
  const [driverSortKey, setDriverSortKey] = useState<TargetSortKey>('name')
  const [driverSortDir, setDriverSortDir] = useState<SortDir>('asc')
  const [constructorSortKey, setConstructorSortKey] = useState<TargetSortKey>('name')
  const [constructorSortDir, setConstructorSortDir] = useState<SortDir>('asc')

  function handleSort(entityType: 'driver' | 'constructor', key: TargetSortKey) {
    if (entityType === 'driver') {
      if (key === driverSortKey) {
        setDriverSortDir((d) => (d === 'asc' ? 'desc' : 'asc'))
      } else {
        setDriverSortKey(key)
        setDriverSortDir(key === 'name' ? 'asc' : 'desc')
      }
    } else {
      if (key === constructorSortKey) {
        setConstructorSortDir((d) => (d === 'asc' ? 'desc' : 'asc'))
      } else {
        setConstructorSortKey(key)
        setConstructorSortDir(key === 'name' ? 'asc' : 'desc')
      }
    }
  }

  if (loading) {
    return <div className="card"><p className="state-message">Loading\u2026</p></div>
  }
  if (error) {
    return <div className="card"><p className="state-message state-message--error">{error}</p></div>
  }

  const withTargets = assets.filter((a) => a.next_targets !== null)

  if (withTargets.length === 0) {
    return (
      <div className="card">
        <p className="state-message">
          No upcoming round targets yet. Upload next round&apos;s prices to unlock points targets.
        </p>
      </div>
    )
  }

  // Group by round first, then sort each subgroup separately
  const rounds = new Map<number, AssetAnalytics[]>()
  for (const asset of withTargets) {
    const rn = asset.next_targets!.round_number
    if (!rounds.has(rn)) rounds.set(rn, [])
    rounds.get(rn)!.push(asset)
  }

  const hasAnyEstimated = withTargets.some((a) => a.next_targets!.price_is_estimated)

  return (
    <div className="targets-view">
      {[...rounds.entries()]
        .sort(([a], [b]) => a - b)
        .map(([roundNumber, group]) => (
          <div key={roundNumber} className="card">
            <h2 className="card-title">Round {roundNumber} &mdash; Points Targets</h2>
            <p className="card-subtitle">Points required for each price-change outcome next weekend.</p>
            {(['driver', 'constructor'] as const).map((entityType) => {
              const subgroup = group.filter((a) => a.entity_type === entityType)
              if (subgroup.length === 0) return null
              
              // Sort this subgroup using the appropriate sort state
              const sortedSubgroup = entityType === 'driver' 
                ? sortAssets(subgroup, driverSortKey, driverSortDir)
                : sortAssets(subgroup, constructorSortKey, constructorSortDir)
              
              return (
                <div key={entityType} className="targets-subgroup">
                  <h3 className="targets-subgroup-title">
                    {entityType === 'driver' ? 'Drivers' : 'Constructors'}
                  </h3>
                  <table className="asset-table">
                    <thead>
                      <tr>
                        <SortTh label="Name"       sortKey="name"   active={entityType === 'driver' ? driverSortKey === 'name' : constructorSortKey === 'name'}   dir={entityType === 'driver' ? driverSortDir : constructorSortDir} onSort={handleSort} entityType={entityType} />
                        <SortTh label="Price"      sortKey="price"  active={entityType === 'driver' ? driverSortKey === 'price' : constructorSortKey === 'price'}  dir={entityType === 'driver' ? driverSortDir : constructorSortDir} onSort={handleSort} entityType={entityType} />
                        <SortTh label="Avoid Drop" sortKey="poor"   active={entityType === 'driver' ? driverSortKey === 'poor' : constructorSortKey === 'poor'}   dir={entityType === 'driver' ? driverSortDir : constructorSortDir} onSort={handleSort} entityType={entityType}
                          title="Minimum points to avoid the maximum price drop (Terrible rating). Locked \u2713 means the formula\u2019s required score is \u22640 \u2014 even scoring 0 pts next round won\u2019t trigger the drop." />
                        <SortTh label="Hit Good"   sortKey="good"   active={entityType === 'driver' ? driverSortKey === 'good' : constructorSortKey === 'good'}   dir={entityType === 'driver' ? driverSortDir : constructorSortDir} onSort={handleSort} entityType={entityType}
                          title="Minimum points to achieve a Good rating and secure a price increase. Locked \u2713 means a Good rating is already guaranteed regardless of next round." />
                        <SortTh label="Hit Great"  sortKey="great"  active={entityType === 'driver' ? driverSortKey === 'great' : constructorSortKey === 'great'}  dir={entityType === 'driver' ? driverSortDir : constructorSortDir} onSort={handleSort} entityType={entityType}
                          title="Minimum points for a Great rating and the maximum price increase. Locked \u2713 means a Great rating is already guaranteed regardless of next round." />
                        <SortTh label="Signal"     sortKey="signal" active={entityType === 'driver' ? driverSortKey === 'signal' : constructorSortKey === 'signal'} dir={entityType === 'driver' ? driverSortDir : constructorSortDir} onSort={handleSort} entityType={entityType} />
                      </tr>
                    </thead>
                    <tbody>
                      {sortedSubgroup.map((asset) => {
                        const t = asset.next_targets!
                        return (
                          <tr key={asset.entity_key}>
                            <td className="asset-name">{asset.entity_name}</td>
                            <td className={t.price_is_estimated ? 'price-estimated' : ''}>
                              {formatPrice(t.price_million, t.price_is_estimated)}
                            </td>
                            <td className={t.points_for_poor  === 0 ? 'target-locked' : ''}>{formatTarget(t.points_for_poor)}</td>
                            <td className={t.points_for_good  === 0 ? 'target-locked' : ''}>{formatTarget(t.points_for_good)}</td>
                            <td className={t.points_for_great === 0 ? 'target-locked' : ''}>{formatTarget(t.points_for_great)}</td>
                            <td><SignalBadge signal={asset.signal} /></td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                </div>
              )
            })}
          </div>
        ))}
      {hasAnyEstimated && (
        <p className="estimated-note">
          ~ Prices marked with a tilde are estimated (last known price \u00b1 predicted delta).
          Upload next round&apos;s official prices for exact targets.
        </p>
      )}
    </div>
  )
}
