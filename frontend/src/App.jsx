import React, { useState } from 'react'
import JobForm from './components/JobForm'
import ScoreCard from './components/ScoreCard'
import ResumeOutput from './components/ResumeOutput'
import JobTracker from './components/JobTracker'
import PipelineStatus from './components/PipelineStatus'

const tabs = ['New Application', 'Job Tracker', 'Pipeline Status']

export default function App() {
  const [activeTab, setActiveTab] = useState('New Application')
  const [result, setResult] = useState(null)

  const handleResult = (data) => {
    setResult(data)
  }

  return (
    <div style={{ minHeight: '100vh', background: '#0f0f0f', color: '#e0e0e0' }}>
      {/* Header */}
      <header style={{
        padding: '24px 40px',
        borderBottom: '1px solid #333',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between'
      }}>
        <h1 style={{ margin: 0, fontSize: '24px', fontWeight: 700, color: '#4ade80' }}>
          Job Search Automation
        </h1>
        <nav style={{ display: 'flex', gap: '8px' }}>
          {tabs.map((tab) => (
            <button
              key={tab}
              onClick={() => { setActiveTab(tab); if (tab === 'New Application') setResult(null); }}
              style={{
                padding: '10px 24px',
                borderRadius: '8px',
                border: 'none',
                cursor: 'pointer',
                fontSize: '14px',
                fontWeight: 600,
                background: activeTab === tab ? '#4ade80' : 'transparent',
                color: activeTab === tab ? '#0f0f0f' : '#e0e0e0',
                transition: 'all 0.2s'
              }}
            >
              {tab}
            </button>
          ))}
        </nav>
      </header>

      {/* Content */}
      <main style={{ maxWidth: '1200px', margin: '0 auto', padding: '32px 40px' }}>
        {activeTab === 'New Application' && (
          <div>
            <JobForm onResult={handleResult} />
            {result && (
              <div style={{ marginTop: '32px', display: 'flex', flexDirection: 'column', gap: '32px' }}>
                <ScoreCard
                  matchScore={result.match_score}
                  matchedSkills={result.matched_skills}
                  missingSkills={result.missing_skills}
                  gapAnalysis={result.gap_analysis}
                />
                <ResumeOutput
                  originalResume={result.original_resume}
                  tailoredResume={result.tailored_resume}
                />
              </div>
            )}
          </div>
        )}
        {activeTab === 'Job Tracker' && <JobTracker />}
        {activeTab === 'Pipeline Status' && <PipelineStatus />}
      </main>
    </div>
  )
}
