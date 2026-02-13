import React from 'react'
import { useNavigate } from 'react-router-dom'
import { X, Loader2, FileText, CheckCircle, AlertCircle } from 'lucide-react'
import { useJobs } from '../contexts/JobContext'

function JobProgressBar() {
  const { activeJobs, cancelJob } = useJobs()
  const navigate = useNavigate()

  // Filter to only show jobs that are queued or running
  const visibleJobs = activeJobs.filter(job => ['queued', 'running'].includes(job.status))

  if (visibleJobs.length === 0) {
    return null
  }

  // Get the most recent job
  const currentJob = visibleJobs[0]

  const handleCancel = async (e) => {
    e.stopPropagation()
    await cancelJob(currentJob.id)
  }

  const handleClick = () => {
    navigate(`/document/${currentJob.document_id}`)
  }

  const getStatusIcon = () => {
    switch (currentJob.status) {
      case 'queued':
        return <div className="w-4 h-4 rounded-full bg-yellow-400" />
      case 'running':
        return <Loader2 className="w-4 h-4 animate-spin text-blue-500" />
      default:
        return null
    }
  }

  const getStatusText = () => {
    const progress = currentJob.progress || 0
    const current = currentJob.current_chunk || 0
    const total = currentJob.total_chunks || 0
    const phase = currentJob.phase || 'processing'
    
    switch (currentJob.status) {
      case 'queued':
        return `Queued • ${total} chunks`
      case 'running':
        // Show the correct phase: extracting vs summarizing
        let phaseText = 'Processing'
        if (phase === 'extracting') {
          phaseText = 'Extracting'
        } else if (phase === 'summarizing' || (current > 0 && current >= total)) {
          phaseText = 'Summarizing'
        }
        
        if (current > 0 && total > 0) {
          return `${phaseText} chunk ${current} of ${total} • ${progress}%`
        }
        return `${phaseText} • ${progress}%`
      default:
        return ''
    }
  }

  return (
    <div 
      className="bg-white border-b border-gray-200 px-4 py-2 cursor-pointer hover:bg-gray-50 transition-colors"
      onClick={handleClick}
    >
      <div className="flex items-center justify-between max-w-7xl mx-auto">
        <div className="flex items-center gap-3 flex-1 min-w-0">
          {getStatusIcon()}
          <div className="flex items-center gap-2 min-w-0">
            <FileText className="w-4 h-4 text-gray-400 flex-shrink-0" />
            <span className="text-sm font-medium text-gray-700 truncate">
              Document #{currentJob.document_id}
            </span>
            <span className="text-sm text-gray-500">
              {getStatusText()}
            </span>
          </div>
        </div>
        
        <div className="flex items-center gap-3">
          {/* Progress bar */}
          <div className="w-32 bg-gray-200 rounded-full h-2 hidden sm:block">
            <div 
              className={`h-2 rounded-full transition-all duration-300 ${
                currentJob.status === 'queued' ? 'bg-yellow-400' : 'bg-blue-500'
              }`}
              style={{ width: `${currentJob.progress || 0}%` }}
            />
          </div>
          
          {/* Cancel button */}
          <button
            onClick={handleCancel}
            className="p-1.5 text-gray-400 hover:text-red-500 hover:bg-red-50 rounded transition-colors"
            title="Cancel job"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      </div>
      
      {/* Current section info */}
      {currentJob.current_section && currentJob.status === 'running' && (
        <div className="mt-1 ml-7 text-xs text-gray-500 truncate max-w-7xl mx-auto">
          {currentJob.current_section}
        </div>
      )}
    </div>
  )
}

export default JobProgressBar
