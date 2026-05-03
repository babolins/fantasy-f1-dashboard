import { useState, useMemo } from 'react'
import type { AssetAnalytics, RecentResult, DriverStats, ConstructorStats } from '../types/api'
import { RatingBadge } from './RatingBadge'
import { SignalBadge } from './SignalBadge'
import { PpmSparkline } from './PpmSparkline'

interface Props {
  assets: AssetAnalytics[]
  loading: boolean
  error: string | null
  title?: string
  subtitle?: string
}

type SortKey = 'name' | 'price' | 'rating' | 'delta' | 'signal'
  | 'finishes' | 'quali' | 'incidents'  // driver-only
  | 'pit' | 'q2plus'                    // constructor-only
type SortDir = 'asc' | 'desc'

const RATING_ORDER: Record<string, number> = { Great: 3, Good: 2, Poor: 1, Terrible: 0 }
const SIGNAL_ORDER: Record<string, number> = { Hold: 3, Neutral: 2, Watch: 1, 'Sell Warning': 0 }

function formatDelta(delta: number): string {
  const sign = delta >= 0 ? '+' : '\u2212'
  return `${sign}$${Math.abs(delta).toFixed(1)}M`
}

/** Format a single qualifying or race result as a short position string. */
function formatResult(r: RecentResult): string {
  const st = r.status?.toLowerCase() ?? ''
  if (st === 'did not start') return 'DNS'
  if (st === 'disqualified') return 'DSQ'
  if (r.position) return `P${r.position}`
  // Anything non-null that isn't a classified finish is a DNF
  if (r.status && st !== 'finished' && !st.startsWith('+')) return 'DNF'
  return '\u2014'
}

function formatResultList(results: RecentResult[]): string {
  if (results.length === 0) return '\u2014'
  return results.map(formatResult).join(' \u00b7 ')
}

function formatIncidents(dnf: number, dns: number, dsq: number): string {
  const parts: string[] = []
  if (dnf > 0) parts.push(`${dnf} DNF`)
  if (dns > 0) parts.push(`${dns} DNS`)
  if (dsq > 0) parts.push(`${dsq} DSQ`)
  return parts.length > 0 ? parts.join(' \u00b7 ') : '\u2014'
}

function formatRelativePit(seconds: number | null): string {
  if (seconds === null) return '\u2014'
  const sign = seconds < 0 ? '' : '+'
  return `${sign}${seconds.toFixed(2)}s`
}

function resultListTitle(results: RecentResult[]): string {
  return results
    .map((r) => `R${r.round_number} ${r.session_type === 'Sprint' ? '(Sprint)' : ''}: ${formatResult(r)}`)
    .join(', ')
}

function avgPosition(results: RecentResult[]): number {
  if (results.length === 0) return Infinity
  // Non-finishes (DNS/DNF/DSQ) count as P99 for sort purposes.
  const sum = results.reduce((acc, r) => acc + (r.position ?? 99), 0)
  return sum / results.length
}

function sortAssets(assets: AssetAnalytics[], key: SortKey, dir: SortDir): AssetAnalytics[] {
  const factor = dir === 'asc' ? 1 : -1
  return [...assets].sort((a, b) => {
    const aLast = a.history[a.history.length - 1]
    const bLast = b.history[b.history.length - 1]
    // Assets with no history go to the bottom regardless of sort direction.
    if (!aLast && !bLast) return 0
    if (!aLast) return 1
    if (!bLast) return -1

    let cmp = 0
    switch (key) {
      case 'name':   cmp = a.entity_name.localeCompare(b.entity_name); break
      case 'price':  cmp = aLast.price_million - bLast.price_million;  break
      case 'rating': cmp = (RATING_ORDER[aLast.rating] ?? -1) - (RATING_ORDER[bLast.rating] ?? -1); break
      case 'delta':  cmp = aLast.predicted_delta - bLast.predicted_delta; break
      case 'signal': cmp = (SIGNAL_ORDER[a.signal ?? ''] ?? -1) - (SIGNAL_ORDER[b.signal ?? ''] ?? -1); break
      case 'finishes': cmp = avgPosition(a.driver_stats?.recent_finishes ?? []) - avgPosition(b.driver_stats?.recent_finishes ?? []); break
      case 'quali':    cmp = avgPosition(a.driver_stats?.recent_qualifying ?? []) - avgPosition(b.driver_stats?.recent_qualifying ?? []); break
      case 'incidents': {
        const aTotal = (a.driver_stats ?? a.constructor_stats)
          ? ((a.driver_stats?.dnf_count ?? a.constructor_stats?.dnf_count ?? 0)
           + (a.driver_stats?.dns_count ?? a.constructor_stats?.dns_count ?? 0)
           + (a.driver_stats?.dsq_count ?? a.constructor_stats?.dsq_count ?? 0))
          : 0
        const bTotal = (b.driver_stats ?? b.constructor_stats)
          ? ((b.driver_stats?.dnf_count ?? b.constructor_stats?.dnf_count ?? 0)
           + (b.driver_stats?.dns_count ?? b.constructor_stats?.dns_count ?? 0)
           + (b.driver_stats?.dsq_count ?? b.constructor_stats?.dsq_count ?? 0))
          : 0
        cmp = aTotal - bTotal; break
      }
      case 'pit': {
        const aP = a.constructor_stats?.relative_pitstop_seconds
        const bP = b.constructor_stats?.relative_pitstop_seconds
        if (aP == null && bP == null) { cmp = 0; break }
        if (aP == null) return 1
        if (bP == null) return -1
        cmp = aP - bP; break
      }
      case 'q2plus': cmp = (a.constructor_stats?.q2_plus_count ?? -1) - (b.constructor_stats?.q2_plus_count ?? -1); break
    }
    return cmp * factor
  })
}

function SortTh({
  label, title: titleAttr, sortKey, active, dir, onSort,
}: {
  label: string; title?: string; sortKey: SortKey; active: boolean; dir: SortDir; onSort: (k: SortKey) => void
}) {
  const indicator = active ? (dir === 'desc' ? ' ▼' : ' ▲') : ''
  return (
    <th
      className={`sortable${active ? ' sortable--active' : ''}`}
      onClick={() => onSort(sortKey)}
      title={titleAttr ?? `Sort by ${label}`}
    >
      {label}{indicator}
    </th>
  )
}

export function AssetTable({ assets, loading, error, title, subtitle }: Props) {
  const [sortKey, setSortKey] = useState<SortKey>('rating')
  const [sortDir, setSortDir] = useState<SortDir>('desc')

  function handleSort(key: SortKey) {
    if (key === sortKey) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'))
    } else {
      setSortKey(key)
      // Position-based and pit columns: ascending = best first (lowest number / most negative).
      // Everything else: descending = best first.
      setSortDir(key === 'finishes' || key === 'quali' || key === 'pit' || key === 'incidents' ? 'asc' : 'desc')
    }
  }

  const sorted = useMemo(() => sortAssets(assets, sortKey, sortDir), [assets, sortKey, sortDir])

  return (
    <div className="card">
      {title && <h2 className="card-title">{title}</h2>}
      {subtitle && <p className="card-subtitle">{subtitle}</p>}
      {loading && <p className="state-message">Loading\u2026</p>}
      {!loading && error && <p className="state-message state-message--error">{error}</p>}
      {!loading && !error && assets.length === 0 && (
        <p className="state-message">No data for this season. Upload prices and points to get started.</p>
      )}
      {!loading && !error && assets.length > 0 && (
        <table className="asset-table">
          <thead>
            <tr>
              <SortTh label="Name"          sortKey="name"   active={sortKey==='name'}   dir={sortDir} onSort={handleSort} />
              <SortTh label="Price"         sortKey="price"  active={sortKey==='price'}  dir={sortDir} onSort={handleSort} />
              <SortTh label="Rating"        sortKey="rating" active={sortKey==='rating'} dir={sortDir} onSort={handleSort} />
              <SortTh label="Predicted Delta" sortKey="delta" active={sortKey==='delta'} dir={sortDir} onSort={handleSort} />
              <th>PPM Trend</th>
              <SortTh label="Signal"        sortKey="signal" active={sortKey==='signal'} dir={sortDir} onSort={handleSort} />
              {assets[0]?.entity_type === 'driver' && (
                <>
                  <SortTh label="Last 3 Finishes" sortKey="finishes"  active={sortKey==='finishes'}  dir={sortDir} onSort={handleSort} title="Last 3 race/sprint finishes. Sorts by average position (non-finishes count as P99)." />
                  <SortTh label="Last 3 Quali"    sortKey="quali"     active={sortKey==='quali'}     dir={sortDir} onSort={handleSort} title="Last 3 qualifying results. Sorts by average position." />
                  <SortTh label="Incidents"        sortKey="incidents" active={sortKey==='incidents'} dir={sortDir} onSort={handleSort} title="DNF / DNS / DSQ counts this season. Sorts by total incidents." />
                </>
              )}
              {assets[0]?.entity_type === 'constructor' && (
                <>
                  <SortTh label="Pit Stop Delta" sortKey="pit"       active={sortKey==='pit'}       dir={sortDir} onSort={handleSort} title="Average pit stop transit time relative to the field average, across all races this season. Transit time = pit entry to pit exit (includes stationary stop + pit lane entry/exit crawl). All constructors share the same pit lane speed limits, so the crawl distance is the main source of variance — this figure is primarily a measure of stop execution speed. Negative = faster than average." />
                  <SortTh label="Q2+ / Q3"       sortKey="q2plus"    active={sortKey==='q2plus'}    dir={sortDir} onSort={handleSort} title="Total Q2+ appearances (both drivers combined). Q2+ = qualifying position ≤ 15. Q3 = qualifying position ≤ 10. Sorts by Q2+ count." />
                  <SortTh label="Incidents"       sortKey="incidents" active={sortKey==='incidents'} dir={sortDir} onSort={handleSort} title="DNF / DNS / DSQ counts across both drivers this season. Sorts by total incidents." />
                </>
              )}
            </tr>
          </thead>
          <tbody>
            {sorted.map((asset) => {
              const last = asset.history[asset.history.length - 1]
              if (!last) return null
              const ppmValues = asset.history.map((h) => h.ppm)
              const deltaClass =
                last.predicted_delta > 0
                  ? 'delta delta--positive'
                  : last.predicted_delta < 0
                    ? 'delta delta--negative'
                    : 'delta'

              const ds: DriverStats | null = asset.driver_stats ?? null
              const cs: ConstructorStats | null = asset.constructor_stats ?? null

              return (
                <tr key={asset.entity_key}>
                  <td className="asset-name">{asset.entity_name}</td>
                  <td>${last.price_million.toFixed(1)}M</td>
                  <td><RatingBadge rating={last.rating} /></td>
                  <td className={deltaClass}>{formatDelta(last.predicted_delta)}</td>
                  <td><PpmSparkline values={ppmValues} /></td>
                  <td><SignalBadge signal={asset.signal} /></td>
                  {asset.entity_type === 'driver' && (
                    <>
                      <td className="ff1-stat" title={ds ? resultListTitle(ds.recent_finishes) : undefined}>
                        {ds ? formatResultList(ds.recent_finishes) : '\u2014'}
                      </td>
                      <td className="ff1-stat" title={ds ? resultListTitle(ds.recent_qualifying) : undefined}>
                        {ds ? formatResultList(ds.recent_qualifying) : '\u2014'}
                      </td>
                      <td className="ff1-stat">
                        {ds ? formatIncidents(ds.dnf_count, ds.dns_count, ds.dsq_count) : '\u2014'}
                      </td>
                    </>
                  )}
                  {asset.entity_type === 'constructor' && (
                    <>
                      <td className={`ff1-stat${cs && cs.relative_pitstop_seconds !== null ? (cs.relative_pitstop_seconds < 0 ? ' pit--fast' : ' pit--slow') : ''}`}>
                        {cs ? formatRelativePit(cs.relative_pitstop_seconds) : '\u2014'}
                      </td>
                      <td className="ff1-stat">
                        {cs ? `${cs.q2_plus_count} / ${cs.q3_count}` : '\u2014'}
                      </td>
                      <td className="ff1-stat">
                        {cs ? formatIncidents(cs.dnf_count, cs.dns_count, cs.dsq_count) : '\u2014'}
                      </td>
                    </>
                  )}
                </tr>
              )
            })}
          </tbody>
        </table>
      )}
    </div>
  )
}

