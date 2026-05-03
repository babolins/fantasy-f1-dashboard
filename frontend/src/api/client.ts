import type { AssetAnalytics } from '../types/api'

export async function fetchAssets(season: number): Promise<AssetAnalytics[]> {
  const response = await fetch(`/api/assets?season=${season}`)
  if (!response.ok) {
    throw new Error(`Failed to fetch assets: ${response.status} ${response.statusText}`)
  }
  return response.json() as Promise<AssetAnalytics[]>
}

export async function uploadValues(file: File): Promise<{ upserted: number }> {
  const form = new FormData()
  form.append('file', file)
  const response = await fetch('/api/upload/values', { method: 'POST', body: form })
  if (!response.ok) {
    const err = await response.json().catch(() => ({})) as { detail?: string }
    throw new Error(err.detail ?? response.statusText)
  }
  return response.json() as Promise<{ upserted: number }>
}

export async function uploadPoints(file: File): Promise<{ upserted: number }> {
  const form = new FormData()
  form.append('file', file)
  const response = await fetch('/api/upload/points', { method: 'POST', body: form })
  if (!response.ok) {
    const err = await response.json().catch(() => ({})) as { detail?: string }
    throw new Error(err.detail ?? response.statusText)
  }
  return response.json() as Promise<{ upserted: number }>
}

export async function triggerIngest(season: number): Promise<{ status: string }> {
  const response = await fetch(`/api/ingest?season=${season}`, { method: 'POST' })
  if (!response.ok) throw new Error(`Ingest trigger failed: ${response.statusText}`)
  return response.json() as Promise<{ status: string }>
}
