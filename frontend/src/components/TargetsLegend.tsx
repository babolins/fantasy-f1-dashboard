export function TargetsLegend() {
  return (
    <div className="card">
      <p className="legend-title">How to use points targets</p>
      <div className="legend-grid">
        <div className="legend-item">
          <span className="legend-term">Avoid Drop</span>
          <span className="legend-desc">
            Minimum points needed to stay out of a Terrible rating and avoid the maximum price
            drop. <strong>Locked ✓</strong> means the formula's required score works out to
            zero or negative — the last two rounds' performance already guarantees this outcome
            regardless of next weekend's result, even if the driver or team scores 0 points.
          </span>
        </div>
        <div className="legend-item">
          <span className="legend-term">Hit Good</span>
          <span className="legend-desc">
            Points needed to achieve a Good rating and secure a price <em>increase</em>.
            This is the primary target for Tier B budget picks you want to hold. The rating
            formula weights the last two rounds alongside next weekend — so a strong recent run
            means fewer points are needed. <strong>Locked ✓</strong> means a Good rating is
            already secured regardless of next weekend.
          </span>
        </div>
        <div className="legend-item">
          <span className="legend-term">Hit Great</span>
          <span className="legend-desc">
            Points needed for a Great rating and the maximum price increase. Tier B assets gain
            $0.6M on a Great — worth targeting if the number is within reach. <strong>Locked ✓</strong>{' '}
            means a Great is already guaranteed by the last two rounds (rare, but possible after
            two consecutive standout weekends).
          </span>
        </div>
        <div className="legend-item">
          <span className="legend-term">~Price</span>
          <span className="legend-desc">
            Prices prefixed with ~ are estimated (last known price ± predicted delta) because
            next round's official prices haven't been published yet. Upload the prices CSV once
            they're available for exact point targets.
          </span>
        </div>
      </div>
    </div>
  )
}
