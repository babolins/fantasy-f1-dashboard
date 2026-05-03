import { useState, useRef } from 'react'
import type { DragEvent, ChangeEvent } from 'react'
import { uploadValues, uploadPoints, triggerIngest } from '../api/client'

type UploadState =
  | { kind: 'idle' }
  | { kind: 'dragging' }
  | { kind: 'uploading' }
  | { kind: 'success'; upserted: number }
  | { kind: 'error'; message: string }

interface DropZoneProps {
  label: string
  hint: string
  csvHeaders: string
  onUpload: (file: File) => Promise<{ upserted: number }>
  onSuccess: () => void
}

function DropZone({ label, hint, csvHeaders, onUpload, onSuccess }: DropZoneProps) {
  const [state, setState] = useState<UploadState>({ kind: 'idle' })
  const inputRef = useRef<HTMLInputElement>(null)

  async function handleFile(file: File) {
    setState({ kind: 'uploading' })
    try {
      const result = await onUpload(file)
      setState({ kind: 'success', upserted: result.upserted })
      onSuccess()
    } catch (err) {
      setState({ kind: 'error', message: err instanceof Error ? err.message : 'Upload failed' })
    }
  }

  function onDrop(e: DragEvent<HTMLDivElement>) {
    e.preventDefault()
    const file = e.dataTransfer.files[0]
    if (file) void handleFile(file)
  }

  function onDragOver(e: DragEvent<HTMLDivElement>) {
    e.preventDefault()
    if (state.kind !== 'uploading') setState({ kind: 'dragging' })
  }

  function onDragLeave() {
    if (state.kind === 'dragging') setState({ kind: 'idle' })
  }

  function onFileInput(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    if (file) void handleFile(file)
  }

  function reset() {
    setState({ kind: 'idle' })
    if (inputRef.current) inputRef.current.value = ''
  }

  const uploading = state.kind === 'uploading'

  return (
    <div className="card">
      <h3 className="card-title">{label}</h3>
      <p className="card-subtitle">{hint}</p>
      <p className="csv-headers"><code>{csvHeaders}</code></p>
      <div
        className={`dropzone${state.kind === 'dragging' ? ' dropzone--active' : ''}${uploading ? ' dropzone--uploading' : ''}`}
        onDrop={onDrop}
        onDragOver={onDragOver}
        onDragLeave={onDragLeave}
        onClick={() => !uploading && inputRef.current?.click()}
        role="button"
        tabIndex={0}
        onKeyDown={(e) => { if (e.key === 'Enter') inputRef.current?.click() }}
        aria-label={`Upload ${label}`}
      >
        <input
          ref={inputRef}
          type="file"
          accept=".csv"
          style={{ display: 'none' }}
          onChange={onFileInput}
        />
        {state.kind === 'idle' && (
          <>
            <span className="dropzone-icon" aria-hidden="true">📂</span>
            <span>Drop your CSV here, <span className="link-text">or click to browse</span></span>
          </>
        )}
        {state.kind === 'dragging' && <span>Release to upload</span>}
        {state.kind === 'uploading' && <span>Uploading…</span>}
        {state.kind === 'success' && (
          <span className="dropzone-success">✓ {state.upserted} rows upserted</span>
        )}
        {state.kind === 'error' && (
          <span className="dropzone-error">✗ {state.message}</span>
        )}
      </div>
      {(state.kind === 'success' || state.kind === 'error') && (
        <button className="btn btn--ghost" onClick={reset}>Upload another</button>
      )}
    </div>
  )
}

type IngestState =
  | { kind: 'idle' }
  | { kind: 'loading' }
  | { kind: 'started'; season: number }
  | { kind: 'error'; message: string }

interface Props {
  season: number
  onDataChanged: () => void
}

export function DataTab({ season, onDataChanged }: Props) {
  const [ingestState, setIngestState] = useState<IngestState>({ kind: 'idle' })

  async function handleIngest() {
    setIngestState({ kind: 'loading' })
    try {
      await triggerIngest(season)
      setIngestState({ kind: 'started', season })
    } catch (err) {
      setIngestState({
        kind: 'error',
        message: err instanceof Error ? err.message : 'Failed to start ingestion',
      })
    }
  }

  return (
    <div className="data-tab">
      <div className="data-tab-uploads">
        <DropZone
          label="Upload Prices"
          hint="After each race weekend, export the prices CSV from the F1 Fantasy game and upload it here."
          csvHeaders="season, round_number, event_name, entity_type, entity_key, entity_name, price_million"
          onUpload={uploadValues}
          onSuccess={onDataChanged}
        />
        <DropZone
          label="Upload Fantasy Points"
          hint="After each race weekend, export the points CSV from the F1 Fantasy game and upload it here."
          csvHeaders="season, round_number, event_name, entity_type, entity_key, entity_name, fantasy_points"
          onUpload={uploadPoints}
          onSuccess={onDataChanged}
        />
      </div>

      <div className="card">
        <h3 className="card-title">Refresh Race Data</h3>
        <p className="card-subtitle">
          Pulls qualifying positions, race results, pitstop times, and free-practice
          race-pace estimates from the FastF1 API for all rounds completed so far in the
          {' '}{season} season. For the current race weekend (before the Grand Prix), it
          estimates race pace from long stints in FP2 (or FP1 on sprint weekends).
          Ingestion runs in the background — reload the dashboard in a few minutes to see
          updated data.
        </p>
        <div className="ingest-form">
          <button
            className="btn btn--primary"
            onClick={() => void handleIngest()}
            disabled={ingestState.kind === 'loading'}
          >
            {ingestState.kind === 'loading' ? 'Starting…' : `Refresh ${season} Race Data`}
          </button>
        </div>
        {ingestState.kind === 'started' && (
          <p className="ingest-status ingest-status--success">
            ✓ Ingestion started for the {ingestState.season} season.
            Reload the dashboard in a few minutes to see updated data.
          </p>
        )}
        {ingestState.kind === 'error' && (
          <p className="ingest-status ingest-status--error">✗ {ingestState.message}</p>
        )}
      </div>
    </div>
  )
}
