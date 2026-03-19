import React, { useState, useEffect, useRef } from 'react'
import { getPipelineRuns, getPipelineStats } from '../api'

const COLLECT_PHASES = ['scraping', 'scoring', 'batch_submitted']
const CHECK_PHASES = ['batch_polling', 'results_collecting', 'results_collected']

const PHASE_LABELS = {
  starting: 'Starting',
  scraping: 'Scraping LinkedIn',
  scoring: 'Analyzing & Scoring',
  batch_submitted: 'Batch Submitted',
  batch_polling: 'Checking Batch',
  results_collecting: 'Collecting Results',
  results_collected: 'Results Collected',
  completed: 'Completed',
}

const STATUS_COLORS = {
  running: '#eab308',
  completed: '#4ade80',
  failed: '#ef4444',
}

function timeAgo(dateStr) {
  if (!dateStr) return ''
  const now = new Date()
  const then = new Date(dateStr + 'Z')
  const diff = Math.floor((now - then) / 1000)
  if (diff < 60) return `${diff}s ago`
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`
  if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`
  return `${Math.floor(diff / 86400)}d ago`
}

function StatCard({ label, value, color }) {
  return (
    <div style={{
      background: '#1a1a1a',
      borderRadius: '8px',
      padding: '16px 20px',
      border: '1px solid #333',
      flex: 1,
      minWidth: '120px',
    }}>
      <div style={{ fontSize: '12px', color: '#888', marginBottom: '4px', textTransform: 'uppercase', letterSpacing: '0.5px' }}>
        {label}
      </div>
      <div style={{ fontSize: '24px', fontWeight: 700, color: color || '#e0e0e0' }}>
        {value}
      </div>
    </div>
  )
}

function PhaseStepper({ phase, phases, detail }) {
  const currentIndex = phases.indexOf(phase)

  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: '4px', marginTop: '12px' }}>
      {phases.map((p, i) => {
        const isDone = currentIndex > i || phase === 'completed'
        const isActive = currentIndex === i && phase !== 'completed'
        return (
          <React.Fragment key={p}>
            <div style={{
              display: 'flex',
              alignItems: 'center',
              gap: '6px',
            }}>
              <div style={{
                width: '8px',
                height: '8px',
                borderRadius: '50%',
                background: isDone ? '#4ade80' : isActive ? '#eab308' : '#555',
                boxShadow: isActive ? '0 0 8px #eab308' : 'none',
              }} />
              <span style={{
                fontSize: '11px',
                color: isDone ? '#4ade80' : isActive ? '#eab308' : '#555',
                fontWeight: isActive ? 600 : 400,
              }}>
                {PHASE_LABELS[p] || p}
              </span>
            </div>
            {i < phases.length - 1 && (
              <div style={{
                flex: 1,
                height: '1px',
                background: isDone ? '#4ade80' : '#333',
                minWidth: '16px',
              }} />
            )}
          </React.Fragment>
        )
      })}
    </div>
  )
}

function PhaseDetail({ detail, phase, finishedAt, allRuns }) {
  if (!detail || Object.keys(detail).length === 0) return null

  const items = []

  if (detail.jobs_found != null) items.push({ text: `${detail.jobs_found} found` })
  if (detail.after_filter != null) items.push({ text: `${detail.after_filter} after filter` })
  if (detail.new_jobs != null) items.push({ text: `${detail.new_jobs} new` })
  if (phase === 'scoring' && detail.scoring_progress != null) {
    items.push({ text: `scoring ${detail.scoring_progress}/${detail.scoring_total}` })
  }
  if (detail.scored != null) items.push({ text: `${detail.scored} scored` })
  if (detail.skipped != null && detail.skipped > 0) items.push({ text: `${detail.skipped} skipped` })
  if (detail.qualifying != null) items.push({ text: `${detail.qualifying} qualifying`, color: detail.qualifying > 0 ? '#4ade80' : null })
  if (detail.batch_id) items.push({ text: `batch: ${detail.batch_id.slice(0, 12)}...` })
  if (detail.batch_status) items.push({ text: `batch ${detail.batch_status}` })
  if (detail.logged != null) items.push({ text: `${detail.logged} logged`, color: '#4ade80' })
  if (detail.errors != null && detail.errors > 0) items.push({ text: `${detail.errors} errors`, color: '#ef4444' })

  // Show "waiting for batch results" with time since submission for completed collect runs
  if (phase === 'batch_submitted' && detail.batch_id && finishedAt) {
    const sentAgo = timeAgo(finishedAt)
    items.push({ text: `sent ${sentAgo} — waiting for results`, color: '#eab308', icon: true })

    // Find the most recent batch_check run to show last poll time
    if (allRuns) {
      const lastCheck = allRuns.find(r => r.run_type === 'batch_check')
      if (lastCheck) {
        const checkTime = timeAgo(lastCheck.started_at)
        const checkStatus = lastCheck.phase_detail?.batch_status || lastCheck.phase
        items.push({ text: `last checked ${checkTime} (${checkStatus})` })
      }
    }
  }

  if (items.length === 0) return null

  return (
    <div style={{
      display: 'flex',
      flexWrap: 'wrap',
      gap: '6px',
      marginTop: '8px',
    }}>
      {items.map((item, i) => (
        <span key={i} style={{
          fontSize: '11px',
          padding: '2px 8px',
          borderRadius: '4px',
          background: item.color ? `${item.color}15` : '#252525',
          color: item.color || '#aaa',
          border: `1px solid ${item.color ? `${item.color}33` : '#333'}`,
          fontWeight: item.icon ? 500 : 400,
        }}>
          {item.icon && '⏳ '}{item.text}
        </span>
      ))}
    </div>
  )
}

function RunRow({ run, allRuns }) {
  const isCollect = run.run_type === 'collect'
  const phases = isCollect ? COLLECT_PHASES : CHECK_PHASES
  const isRunning = run.status === 'running'

  return (
    <div style={{
      background: '#1a1a1a',
      borderRadius: '10px',
      padding: '20px 24px',
      border: `1px solid ${isRunning ? '#eab30844' : '#333'}`,
    }}>
      <div style={{
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
          <span style={{
            fontSize: '11px',
            padding: '3px 10px',
            borderRadius: '4px',
            background: isCollect ? '#3b82f620' : '#a855f720',
            color: isCollect ? '#3b82f6' : '#a855f7',
            fontWeight: 600,
            textTransform: 'uppercase',
            letterSpacing: '0.5px',
          }}>
            {isCollect ? 'Collect & Scoring' : 'Resume Tailoring Batch'}
          </span>
          <span style={{
            fontSize: '13px',
            color: '#888',
          }}>
            {timeAgo(run.started_at)}
          </span>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
          {isRunning && (
            <div style={{
              width: '6px',
              height: '6px',
              borderRadius: '50%',
              background: '#eab308',
              animation: 'pulse 1.5s ease-in-out infinite',
            }} />
          )}
          <span style={{
            fontSize: '12px',
            fontWeight: 600,
            color: STATUS_COLORS[run.status] || '#888',
          }}>
            {run.status === 'running' ? PHASE_LABELS[run.phase] || run.phase : run.status}
          </span>
        </div>
      </div>

      <PhaseStepper phase={run.phase} phases={phases} detail={run.phase_detail} />
      <PhaseDetail detail={run.phase_detail} phase={run.phase} finishedAt={run.finished_at} allRuns={allRuns} />

      {run.error && (
        <div style={{
          marginTop: '8px',
          fontSize: '12px',
          color: '#ef4444',
          padding: '6px 10px',
          background: 'rgba(239, 68, 68, 0.1)',
          borderRadius: '4px',
        }}>
          {run.error}
        </div>
      )}
    </div>
  )
}

export default function PipelineStatus() {
  const [runs, setRuns] = useState([])
  const [stats, setStats] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const intervalRef = useRef(null)

  const fetchData = async () => {
    try {
      const [runsData, statsData] = await Promise.all([
        getPipelineRuns(15),
        getPipelineStats(),
      ])
      setRuns(runsData.runs || [])
      setStats(statsData)
      setError(null)
    } catch (err) {
      setError(err.message || 'Failed to fetch pipeline status')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchData()

    // Poll faster when a run is active
    const hasRunning = runs.some(r => r.status === 'running')
    const interval = hasRunning ? 10000 : 60000

    intervalRef.current = setInterval(fetchData, interval)
    return () => clearInterval(intervalRef.current)
  }, [runs.some(r => r.status === 'running')])

  if (loading) {
    return (
      <div style={{ textAlign: 'center', padding: '60px', color: '#888' }}>
        Loading pipeline status...
      </div>
    )
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '24px' }}>
      <style>{`
        @keyframes pulse {
          0%, 100% { opacity: 1; }
          50% { opacity: 0.3; }
        }
      `}</style>

      {error && (
        <div style={{
          padding: '14px 18px',
          borderRadius: '8px',
          background: 'rgba(239, 68, 68, 0.1)',
          border: '1px solid #ef4444',
          color: '#ef4444',
          fontSize: '14px',
        }}>
          {error}
        </div>
      )}

      {/* Stats bar */}
      {stats && (
        <div style={{ display: 'flex', gap: '12px', flexWrap: 'wrap' }}>
          <StatCard label="Total Jobs Seen" value={stats.total_seen} />
          <StatCard label="Processed" value={stats.by_status?.processed || 0} color="#4ade80" />
          <StatCard label="Pending Batches" value={stats.pending_batches} color={stats.pending_batches > 0 ? '#eab308' : '#888'} />
          <StatCard label="Last Run" value={stats.last_run ? timeAgo(stats.last_run.started_at) : 'Never'} />
        </div>
      )}

      {/* Next scheduled runs */}
      <div style={{
        background: '#1a1a1a',
        borderRadius: '10px',
        padding: '16px 20px',
        border: '1px solid #333',
        display: 'flex',
        gap: '24px',
        fontSize: '13px',
        color: '#888',
      }}>
        <span>Scheduled: <b style={{ color: '#e0e0e0' }}>8:00 AM</b> & <b style={{ color: '#e0e0e0' }}>6:00 PM</b> daily</span>
        <span>Batch check: <b style={{ color: '#e0e0e0' }}>every 30 min</b></span>
      </div>

      {/* Run history */}
      <div>
        <h2 style={{ margin: '0 0 16px', fontSize: '18px', fontWeight: 600 }}>Run History</h2>
        {runs.length === 0 ? (
          <div style={{
            background: '#1a1a1a',
            borderRadius: '10px',
            padding: '40px',
            border: '1px solid #333',
            textAlign: 'center',
            color: '#888',
          }}>
            No pipeline runs yet. The first run will appear at the next scheduled time.
          </div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
            {runs.filter((run) => {
              // Hide empty batch checks that found nothing
              if (run.run_type === 'batch_check' && run.phase_detail?.pending_batches === 0 && !run.phase_detail?.logged) return false
              return true
            }).map((run) => (
              <RunRow key={run.run_id} run={run} allRuns={runs} />
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
