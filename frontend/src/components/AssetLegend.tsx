export function AssetLegend() {
  return (
    <div className="card">
      <p className="legend-title">How to read this table</p>
      <div className="legend-grid">
        <div className="legend-item">
          <span className="legend-term">Rating</span>
          <span className="legend-desc">
            Based on the 3-race rolling average of Points Per Million (PPM).{' '}
            <strong>Great</strong> → price rises next round;{' '}
            <strong>Terrible</strong> → price drops. Tier B assets (≤$18.5M) move at twice the
            magnitude of Tier A, so budget picks are both the biggest opportunity and the
            biggest risk.
          </span>
        </div>
        <div className="legend-item">
          <span className="legend-term">Predicted Delta</span>
          <span className="legend-desc">
            Expected price change after the next race weekend, based on the current rolling
            average rating. Tier A: ±$0.1–0.3M · Tier B: ±$0.2–0.6M. A Tier B asset dropping
            two rating bands in a row loses $0.8M — avoiding that is more valuable than chasing
            upside.
          </span>
        </div>
        <div className="legend-item">
          <span className="legend-term">PPM Trend</span>
          <span className="legend-desc">
            Sparkline of per-round Points Per Million over each scored round.{' '}
            <span style={{ color: 'var(--color-great)', fontWeight: 600 }}>Green</span> = rising
            scoring efficiency;{' '}
            <span style={{ color: 'var(--color-terrible)', fontWeight: 600 }}>red</span> = falling.
            A red sparkline on a currently Good-rated asset is an early warning before the
            rating itself degrades.
          </span>
        </div>
        <div className="legend-item">
          <span className="legend-term">Signal</span>
          <span className="legend-desc">
            <strong>Hold</strong>: Tier B, Good/Great — keep and accumulate value.{' '}
            <strong>Sell Warning</strong>: Tier B, Poor/Terrible — price drop incoming, sell
            before it compounds.{' '}
            <strong>Watch</strong>: Good rating but PPM declining — sell risk next round.{' '}
            <strong>Neutral</strong>: Tier A asset — premium pick, low price movement magnitude.
          </span>
        </div>
        <div className="legend-item">
          <span className="legend-term">Pit Stop Delta</span>
          <span className="legend-desc">
            Constructors tab only. Average pit stop <em>transit time</em> (pit entry to pit
            exit) relative to the field average per race, averaged over all races this season.
            Transit time includes the stationary stop <em>and</em> the pit lane crawl, but all
            constructors share the same speed limits so crawl distance is roughly equal —
            the delta primarily reflects stop execution speed.{' '}
            <span style={{color: 'var(--color-great)', fontWeight: 600}}>Negative</span> = faster
            than the field average;{' '}
            <span style={{color: 'var(--color-terrible)', fontWeight: 600}}>positive</span> = slower.
            Shows <strong>—</strong> until race data is ingested.
          </span>
        </div>
      </div>
    </div>
  )
}
