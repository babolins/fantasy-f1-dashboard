export type Rating = 'Terrible' | 'Poor' | 'Good' | 'Great'
export type Signal = 'Hold' | 'Sell Warning' | 'Watch' | 'Neutral'

export interface RoundAnalytics {
  round_number: number
  event_name: string
  price_million: number
  fantasy_points: number
  ppm: number
  rolling_avg_ppm: number
  rating: Rating
  predicted_delta: number
}

export interface NextRoundTargets {
  round_number: number
  price_million: number
  price_is_estimated: boolean
  points_for_poor: number
  points_for_good: number
  points_for_great: number
}

export interface RecentResult {
  round_number: number
  session_type: string
  position: number | null
  status: string | null
}

export interface DriverStats {
  recent_finishes: RecentResult[]
  recent_qualifying: RecentResult[]
  dnf_count: number
  dns_count: number
  dsq_count: number
}

export interface ConstructorStats {
  relative_pitstop_seconds: number | null
  pitstop_race_count: number
  q2_plus_count: number
  q3_count: number
  dnf_count: number
  dns_count: number
  dsq_count: number
}

export interface AssetAnalytics {
  entity_key: string
  entity_name: string
  entity_type: 'driver' | 'constructor'
  history: RoundAnalytics[]
  next_targets: NextRoundTargets | null
  signal: Signal | null
  driver_stats: DriverStats | null
  constructor_stats: ConstructorStats | null
}
