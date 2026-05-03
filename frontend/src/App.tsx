import { useState, useEffect, useCallback } from 'react'
import './App.css'
import { fetchAssets } from './api/client'
import type { AssetAnalytics } from './types/api'
import { AssetTable } from './components/AssetTable'
import { TargetsView } from './components/TargetsView'
import { DataTab } from './components/DataTab'
import { AssetLegend } from './components/AssetLegend'
import { TargetsLegend } from './components/TargetsLegend'

const SEASON = 2026

type Tab = 'drivers' | 'constructors' | 'targets' | 'data'

function App() {
  const [activeTab, setActiveTab] = useState<Tab>('drivers')
  const [assets, setAssets] = useState<AssetAnalytics[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const refresh = useCallback(() => {
    setLoading(true)
    setError(null)
    fetchAssets(SEASON)
      .then(setAssets)
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : 'Failed to load data')
      })
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => { refresh() }, [refresh])

  const drivers = assets.filter((a) => a.entity_type === 'driver')
  const constructors = assets.filter((a) => a.entity_type === 'constructor')
  const assetsWithTargets = assets.filter((a) => a.next_targets !== null)

  const lastRound = (() => {
    const withHistory = assets.filter((a) => a.history.length > 0)
    if (withHistory.length === 0) return null
    const h = withHistory[0].history
    return h[h.length - 1]
  })()
  const roundSubtitle = lastRound
    ? `As of Round ${lastRound.round_number} — ${lastRound.event_name}`
    : 'No race data yet — upload prices and points to get started'

  return (
    <div className="app">
      <header className="app-header">
        <div className="app-header-top">
          <div>
            <h1>Fantasy F1 Dashboard</h1>
            <p className="app-subtitle">{SEASON} season · Price change tracking · Hold/Sell signals</p>
          </div>
          <button className="btn btn--header" onClick={refresh} title="Reload data from server">
            ↺ Reload
          </button>
        </div>
        <nav className="tab-nav">
          <button className={activeTab === 'drivers' ? 'tab active' : 'tab'} onClick={() => setActiveTab('drivers')}>
            Drivers
          </button>
          <button className={activeTab === 'constructors' ? 'tab active' : 'tab'} onClick={() => setActiveTab('constructors')}>
            Constructors
          </button>
          <button className={activeTab === 'targets' ? 'tab active' : 'tab'} onClick={() => setActiveTab('targets')}>
            Next Round
          </button>
          <button className={activeTab === 'data' ? 'tab active' : 'tab'} onClick={() => setActiveTab('data')}>
            Data
          </button>
        </nav>
      </header>

      <main className="app-main">
        {activeTab === 'drivers' && (
          <>
            <AssetLegend />
            <AssetTable title="Drivers" subtitle={roundSubtitle} assets={drivers} loading={loading} error={error} />
          </>
        )}
        {activeTab === 'constructors' && (
          <>
            <AssetLegend />
            <AssetTable title="Constructors" subtitle={roundSubtitle} assets={constructors} loading={loading} error={error} />
          </>
        )}
        {activeTab === 'targets' && (
          <>
            <TargetsLegend />
            <TargetsView assets={assetsWithTargets} loading={loading} error={error} />
          </>
        )}
        {activeTab === 'data' && (
          <DataTab season={SEASON} onDataChanged={refresh} />
        )}
      </main>
    </div>
  )
}

export default App
