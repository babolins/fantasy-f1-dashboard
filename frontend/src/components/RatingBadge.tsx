import type { Rating } from '../types/api'

interface Props {
  rating: Rating
}

export function RatingBadge({ rating }: Props) {
  const cls =
    rating === 'Great' ? 'badge badge--great'
    : rating === 'Good' ? 'badge badge--good'
    : rating === 'Poor' ? 'badge badge--poor'
    : 'badge badge--terrible'

  return <span className={cls}>{rating}</span>
}
