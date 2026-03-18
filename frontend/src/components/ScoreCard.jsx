import React from 'react'

function getScoreColor(score) {
  if (score < 60) return '#ef4444'
  if (score <= 75) return '#eab308'
  return '#4ade80'
}

export default function ScoreCard({ matchScore, matchedSkills, missingSkills, gapAnalysis }) {
  const score = matchScore || 0
  const color = getScoreColor(score)
  const radius = 70
  const circumference = 2 * Math.PI * radius
  const offset = circumference - (score / 100) * circumference

  return (
    <div style={{
      background: '#1a1a1a',
      borderRadius: '12px',
      padding: '32px',
      border: '1px solid #333'
    }}>
      <h2 style={{ margin: '0 0 24px', fontSize: '20px', fontWeight: 600 }}>Match Score</h2>

      <div style={{ display: 'flex', gap: '40px', flexWrap: 'wrap' }}>
        {/* SVG Circle Score */}
        <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', flexShrink: 0 }}>
          <svg width="180" height="180" viewBox="0 0 180 180">
            <circle
              cx="90" cy="90" r={radius}
              fill="none"
              stroke="#333"
              strokeWidth="10"
            />
            <circle
              cx="90" cy="90" r={radius}
              fill="none"
              stroke={color}
              strokeWidth="10"
              strokeLinecap="round"
              strokeDasharray={circumference}
              strokeDashoffset={offset}
              transform="rotate(-90 90 90)"
              style={{ transition: 'stroke-dashoffset 0.8s ease' }}
            />
            <text
              x="90" y="85"
              textAnchor="middle"
              fill={color}
              fontSize="42"
              fontWeight="700"
            >
              {score}
            </text>
            <text
              x="90" y="110"
              textAnchor="middle"
              fill="#888"
              fontSize="14"
            >
              / 100
            </text>
          </svg>
        </div>

        {/* Skills */}
        <div style={{ flex: 1, minWidth: '250px' }}>
          {/* Matched Skills */}
          <div style={{ marginBottom: '20px' }}>
            <h3 style={{ margin: '0 0 10px', fontSize: '14px', fontWeight: 600, color: '#4ade80' }}>
              Matched Skills
            </h3>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
              {(matchedSkills || []).map((skill, i) => (
                <span key={i} style={{
                  padding: '5px 14px',
                  borderRadius: '20px',
                  background: 'rgba(74, 222, 128, 0.12)',
                  color: '#4ade80',
                  fontSize: '13px',
                  fontWeight: 500,
                  border: '1px solid rgba(74, 222, 128, 0.3)'
                }}>
                  {skill}
                </span>
              ))}
              {(!matchedSkills || matchedSkills.length === 0) && (
                <span style={{ color: '#555', fontSize: '13px' }}>None</span>
              )}
            </div>
          </div>

          {/* Missing Skills */}
          <div>
            <h3 style={{ margin: '0 0 10px', fontSize: '14px', fontWeight: 600, color: '#ef4444' }}>
              Missing Skills
            </h3>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
              {(missingSkills || []).map((skill, i) => (
                <span key={i} style={{
                  padding: '5px 14px',
                  borderRadius: '20px',
                  background: 'rgba(239, 68, 68, 0.12)',
                  color: '#ef4444',
                  fontSize: '13px',
                  fontWeight: 500,
                  border: '1px solid rgba(239, 68, 68, 0.3)'
                }}>
                  {skill}
                </span>
              ))}
              {(!missingSkills || missingSkills.length === 0) && (
                <span style={{ color: '#555', fontSize: '13px' }}>None</span>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Gap Analysis */}
      {gapAnalysis && gapAnalysis.length > 0 && (
        <div style={{ marginTop: '24px', paddingTop: '24px', borderTop: '1px solid #333' }}>
          <h3 style={{ margin: '0 0 12px', fontSize: '14px', fontWeight: 600, color: '#eab308' }}>
            Gap Analysis
          </h3>
          <ul style={{ margin: 0, paddingLeft: '20px', lineHeight: '1.8' }}>
            {gapAnalysis.map((item, i) => (
              <li key={i} style={{ fontSize: '14px', color: '#aaa' }}>{item}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}
