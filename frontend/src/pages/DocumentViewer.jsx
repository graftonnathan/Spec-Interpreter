import { useEffect, useState, useMemo, memo, useRef } from 'react'
import { useParams } from 'react-router-dom'
import { 
  Loader2, 
  Play, 
  FileText, 
  Image as ImageIcon,
  AlertCircle,
  RefreshCw,
  Settings2,
  X,
  BookOpen,
  ChevronDown,
  ChevronRight,
  Trash2,
  XOctagon,
  List,
  Download
} from 'lucide-react'
import ChunkViewer from '../components/ChunkViewer'
import ImageViewer from '../components/ImageViewer'
import ProgressBar from '../components/ProgressBar'
import { useJobs } from '../contexts/JobContext'

// Memoized summary content component to prevent re-renders
const SummaryContent = memo(function SummaryContent({ summaryText }) {
  // Memoize the processed content to avoid re-parsing on every render
  const processedContent = useMemo(() => {
    if (!summaryText) return []
    return summaryText.split('\n').map((paragraph, i) => ({
      id: i,
      text: paragraph,
      isHeading: paragraph.startsWith('**') && paragraph.endsWith('**'),
      isNumbered: /^[0-9]+\./.test(paragraph)
    }))
  }, [summaryText])

  return (
    <div className="summary-output prose prose-sm max-w-none dark:prose-invert">
      {processedContent.map(({ id, text, isHeading, isNumbered }) => {
        if (isHeading) {
          return (
            <h3 key={id} className="text-lg font-semibold text-gray-900 dark:text-gray-300 mt-6 mb-3">
              {text.replace(/\*\*/g, '')}
            </h3>
          )
        }
        if (isNumbered) {
          return (
            <div key={id} className="ml-4 mb-2 text-gray-700 dark:text-gray-500">
              {text}
            </div>
          )
        }
        return (
          <p key={id} className="mb-4 text-gray-700 dark:text-gray-500 leading-relaxed">
            {text}
          </p>
        )
      })}
    </div>
  )
})

// Memoized summary card for the list view
const SummaryCard = memo(function SummaryCard({ summary, isExpanded, onClick }) {
  const handleClick = () => {
    onClick(summary.id)
  }

  return (
    <div
      onClick={handleClick}
      className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-lg p-4 cursor-pointer hover:border-primary-300 dark:hover:border-primary-700 hover:shadow-sm transition-all"
    >
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-full bg-primary-100 dark:bg-primary-900/30 flex items-center justify-center">
            <BookOpen className="w-5 h-5 text-primary-600 dark:text-primary-400" />
          </div>
          <div>
            <h4 className="font-medium text-gray-900 dark:text-gray-100">
              {summary.profile_name || 'General'} Summary
            </h4>
            <p className="text-sm text-gray-500 dark:text-gray-400">
              {summary.chunks_summarized} of {summary.total_chunks} chunks • {' '}
              {new Date(summary.created_at).toLocaleDateString()}
            </p>
          </div>
        </div>
        <ChevronRight className="w-5 h-5 text-gray-400 dark:text-gray-500" />
      </div>

      {/* Preview */}
      <div className="mt-3 pt-3 border-t border-gray-100 dark:border-gray-700">
        <p className="text-sm text-gray-600 dark:text-gray-300 line-clamp-2">
          {summary.summary_text ? summary.summary_text.substring(0, 200) + '...' : 'No preview available'}
        </p>
      </div>
    </div>
  )
})

// Memoized sidebar summary button
const SummarySidebarButton = memo(function SummarySidebarButton({ summary, isExpanded, onClick }) {
  const handleClick = () => {
    onClick(summary.id)
  }

  return (
    <button
      onClick={handleClick}
      className={`w-full text-left p-3 rounded-lg transition-colors ${
        isExpanded
          ? 'bg-primary-50 dark:bg-primary-900/20 border border-primary-200 dark:border-primary-800'
          : 'bg-white dark:bg-gray-700 border border-gray-200 dark:border-gray-600 hover:border-gray-300 dark:hover:border-gray-500'
      }`}
    >
      <div className="font-medium text-sm text-gray-900 dark:text-gray-100">
        {summary.profile_name || 'General'}
      </div>
      <div className="text-xs text-gray-500 dark:text-gray-400 mt-1">
        {new Date(summary.created_at).toLocaleDateString()}
      </div>
      <div className="text-xs text-gray-400 dark:text-gray-500 mt-1">
        {summary.chunks_summarized} chunks
      </div>
    </button>
  )
})

// Main summary content view - memoized to prevent re-renders
const SummaryContentView = memo(function SummaryContentView({ summaries, expandedSummaries, onToggleExpand, onDelete }) {
  // Memoize the selected summary lookup - only recompute when expandedSummaries or summaries change
  const selectedSummary = useMemo(() => {
    return summaries.find(s => expandedSummaries[s.id])
  }, [summaries, expandedSummaries])

  // Export summary handler
  const handleExport = async (format = 'txt') => {
    if (!selectedSummary) return
    
    try {
      const response = await fetch(`/api/summaries/${selectedSummary.id}/export?format=${format}`)
      if (!response.ok) {
        throw new Error('Export failed')
      }
      
      // Get the blob from response
      const blob = await response.blob()
      const url = window.URL.createObjectURL(blob)
      
      // Create temporary link to trigger download
      const link = document.createElement('a')
      link.href = url
      
      // Get filename from Content-Disposition header or use default
      const contentDisposition = response.headers.get('Content-Disposition')
      let filename = `${selectedSummary.profile_name || 'Summary'}.${format}`
      if (contentDisposition) {
        const match = contentDisposition.match(/filename="(.+)"/)
        if (match) filename = match[1]
      }
      link.download = filename
      
      document.body.appendChild(link)
      link.click()
      document.body.removeChild(link)
      window.URL.revokeObjectURL(url)
    } catch (error) {
      console.error('Export error:', error)
      alert('Failed to export summary')
    }
  }

  if (selectedSummary) {
    return (
      <div className="max-w-4xl mx-auto">
        <div className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-lg overflow-hidden">
          <div className="flex items-center justify-between p-4 bg-gray-50 dark:bg-gray-900 border-b border-gray-200 dark:border-gray-700">
            <div>
              <h2 className="text-xl font-semibold text-gray-900 dark:text-gray-100">
                {selectedSummary.profile_name || 'General'} Summary
              </h2>
              <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
                {selectedSummary.chunks_summarized} of {selectedSummary.total_chunks} chunks • {' '}
                Created {new Date(selectedSummary.created_at).toLocaleString()}
              </p>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => handleExport('txt')}
                className="flex items-center gap-1.5 px-3 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 hover:text-gray-900 transition-colors"
                title="Export as text file"
              >
                <Download className="w-4 h-4" />
                <span className="hidden sm:inline">Export</span>
              </button>
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation()
                  e.preventDefault()
                  onDelete(selectedSummary.id)
                }}
                className="p-2 text-gray-400 hover:text-red-600 hover:bg-red-50 dark:hover:bg-red-900/30 rounded-lg"
                title="Delete summary"
              >
                <Trash2 className="w-5 h-5" />
              </button>
            </div>
          </div>

          <div className="p-6">
            {selectedSummary?.summary_text ? (
              <SummaryContent summaryText={selectedSummary.summary_text} />
            ) : (
              <div className="text-gray-500 dark:text-gray-400 text-center py-8">
                No summary content available. The summary may still be generating.
              </div>
            )}
          </div>
        </div>
      </div>
    )
  }

  // No summary selected - show all as cards
  return (
    <div className="max-w-4xl mx-auto">
      <div className="flex items-center justify-between mb-6">
        <h3 className="text-lg font-medium text-gray-900 dark:text-gray-100">Available Summaries</h3>
        <span className="text-sm text-gray-500 dark:text-gray-400">
          Click a profile on the left to view
        </span>
      </div>
      
      <div className="grid gap-4">
        {summaries.map(summary => (
          <SummaryCard 
            key={summary.id} 
            summary={summary}
            isExpanded={expandedSummaries[summary.id]}
            onClick={onToggleExpand}
          />
        ))}
      </div>
    </div>
  )
})

function DocumentViewer() {
  const { id } = useParams()
  const { activeJobs, createSummarizationJob, cancelJob, getDocumentJob, setImmediateProcessing, clearImmediateProcessing, isImmediateProcessing } = useJobs()
  const [showQueuePanel, setShowQueuePanel] = useState(false)
  const [document, setDocument] = useState(null)
  const [chunks, setChunks] = useState([])
  const [images, setImages] = useState([])
  const [summaries, setSummaries] = useState([])
  const [loading, setLoading] = useState(true)
  const [processing, setProcessing] = useState(false)
  const [activeTab, setActiveTab] = useState(() => {
    // Load from localStorage on initial render
    return localStorage.getItem('documentViewer_activeTab') || 'chunks'
  })
  const [error, setError] = useState(null)
  
  // Profile and progress state
  const [profiles, setProfiles] = useState([])
  const [selectedProfileIds, setSelectedProfileIds] = useState(() => {
    // Load from localStorage on initial render
    const saved = localStorage.getItem('documentViewer_selectedProfileIds')
    return saved ? JSON.parse(saved) : []
  })  // Multi-select
  const [showProfileSelector, setShowProfileSelector] = useState(false)
  const [expandedSummaries, setExpandedSummaries] = useState({})
  const [progress, setProgress] = useState({ show: false, percent: 0, message: '', isComplete: false })

  // BUG FIX 3: Use JobContext for immediate processing tracking (persists across tab switches)
  const immediateProcessing = isImmediateProcessing(id)

  // Job status for this document - PERSISTS across tab switches because JobContext is at App level
  const documentJob = getDocumentJob(id)
  const isJobActive = documentJob && ['queued', 'running'].includes(documentJob.status)

  // Derive docSummarizing from job status OR immediate processing state
  const docSummarizing = isJobActive || immediateProcessing

  useEffect(() => {
    fetchDocument()
    fetchProfiles()
    fetchSummaries()
  }, [id])

  // Save activeTab to localStorage when it changes
  useEffect(() => {
    localStorage.setItem('documentViewer_activeTab', activeTab)
  }, [activeTab])

  // Save selectedProfileIds to localStorage when it changes
  useEffect(() => {
    localStorage.setItem('documentViewer_selectedProfileIds', JSON.stringify(selectedProfileIds))
  }, [selectedProfileIds])

  // Refetch summaries when a job completes
  const prevJobActiveRef = useRef(false)
  useEffect(() => {
    // If job was active and now it's not, refresh summaries
    if (prevJobActiveRef.current && !isJobActive) {
      fetchSummaries()
    }
    prevJobActiveRef.current = isJobActive
  }, [isJobActive])

  // Poll for immediate summarization progress
  const [immediateProgress, setImmediateProgress] = useState(null)
  useEffect(() => {
    console.log('[Frontend] immediateProcessing changed:', immediateProcessing)
    if (!immediateProcessing) {
      console.log('[Frontend] Clearing immediateProgress because immediateProcessing is false')
      setImmediateProgress(null)
      return
    }

    let pollCount = 0
    const pollProgress = async () => {
      pollCount++
      try {
        console.log(`[Frontend] Polling progress for doc ${id} (poll #${pollCount})`)
        const response = await fetch(`/api/documents/${id}/summarize-progress`)
        console.log(`[Frontend] Progress response status: ${response.status}`)
        if (response.ok) {
          const data = await response.json()
          console.log(`[Frontend] Progress data:`, data)
          if (data.status === 'active') {
            console.log(`[Frontend] Setting immediateProgress: progress=${data.progress}, profile=${data.current_profile}`)
            setImmediateProgress(data)
          } else {
            console.log(`[Frontend] Progress status not active: ${data.status}`)
          }
        }
      } catch (error) {
        console.error('[Frontend] Failed to fetch progress:', error)
      }
    }

    // Poll immediately and then every 500ms
    pollProgress()
    const interval = setInterval(pollProgress, 250)

    return () => {
      console.log('[Frontend] Cleaning up progress polling interval')
      clearInterval(interval)
    }
  }, [immediateProcessing, id])

  const fetchDocument = async () => {
    setLoading(true)
    setError(null)
    try {
      const response = await fetch(`/api/documents/${id}`)
      if (!response.ok) {
        if (response.status === 404) {
          setError('Document not found')
          setDocument(null)
        } else {
          throw new Error(`HTTP ${response.status}`)
        }
        return
      }
      const data = await response.json()
      if (!data.document) {
        setError('Document not found')
        setDocument(null)
        return
      }
      setDocument(data.document)
      setChunks(data.chunks || [])
      setImages(data.images || [])
    } catch (error) {
      console.error('Failed to fetch document:', error)
      setError('Failed to load document')
      setDocument(null)
    } finally {
      setLoading(false)
    }
  }

  const fetchSummaries = async () => {
    try {
      const response = await fetch(`/api/documents/${id}/summaries`)
      if (response.ok) {
        const data = await response.json()
        // Ensure data is an array and filter out any invalid entries
        const validSummaries = Array.isArray(data) ? data.filter(s => s && s.id) : []
        setSummaries(validSummaries)
      } else {
        console.error('Failed to fetch summaries:', response.status, await response.text())
        setSummaries([])
      }
    } catch (error) {
      console.error('Failed to fetch summaries:', error)
      setSummaries([])
    }
  }

  const fetchProfiles = async () => {
    try {
      const response = await fetch('/api/profiles')
      if (response.ok) {
        const data = await response.json()
        setProfiles(data)
      }
    } catch (error) {
      console.error('Failed to fetch profiles:', error)
    }
  }

  // Simulate progress for processing
  const simulateProgress = (callback) => {
    setProgress({ show: true, percent: 0, message: 'Initializing...', isComplete: false })
    
    const steps = [
      { percent: 10, message: 'Reading PDF...', delay: 300 },
      { percent: 30, message: 'Extracting text structure...', delay: 600 },
      { percent: 50, message: 'Detecting sections...', delay: 800 },
      { percent: 70, message: 'Extracting images...', delay: 1000 },
      { percent: 90, message: 'Running OCR...', delay: 1200 },
      { percent: 100, message: 'Complete!', delay: 1500 },
    ]
    
    let currentStep = 0
    
    const runStep = () => {
      if (currentStep >= steps.length) {
        setProgress(prev => ({ ...prev, isComplete: true }))
        setTimeout(() => {
          setProgress({ show: false, percent: 0, message: '', isComplete: false })
          if (callback) callback()
        }, 500)
        return
      }
      
      const step = steps[currentStep]
      setProgress({ show: true, percent: step.percent, message: step.message, isComplete: false })
      currentStep++
      setTimeout(runStep, step.delay)
    }
    
    runStep()
  }

  const handleProcess = async () => {
    setProcessing(true)
    setError(null)
    
    // Start progress simulation
    simulateProgress()
    
    try {
      // Use first selected profile if any
      const profileId = selectedProfileIds.length > 0 ? selectedProfileIds[0] : null
      const url = profileId 
        ? `/api/documents/${id}/process?profile_id=${profileId}`
        : `/api/documents/${id}/process`
      
      const response = await fetch(url, { method: 'POST' })
      if (!response.ok) {
        const errorData = await response.json()
        throw new Error(errorData.detail || 'Processing failed')
      }
      
      const result = await response.json()
      console.log('Processing complete:', result)
      
      await fetchDocument()
    } catch (error) {
      setError(error.message)
    } finally {
      setProcessing(false)
    }
  }

  const handleCancelSummarization = async () => {
    if (documentJob) {
      await cancelJob(documentJob.id)
    } else if (immediateProcessing) {
      // Cancel immediate summarization via the summarize-cancel endpoint
      try {
        await fetch(`/api/documents/${id}/summarize-cancel`, { method: 'POST' })
        // BUG FIX 3: Clear immediate processing state via JobContext (persists across tabs)
        clearImmediateProcessing(id)
      } catch (error) {
        console.error('Failed to cancel summarization:', error)
      }
    }
  }

  // Extraction-first document summarization - BUG FIX 3: Use JobContext for state persistence
  const handleDocumentSummary = async () => {
    console.log('[Frontend] handleDocumentSummary START for doc_id:', id)
    setError(null)
    // BUG FIX 3: Set immediate processing state via JobContext (persists across tabs)
    console.log('[Frontend] Setting immediateProcessing to true')
    setImmediateProcessing(id, true)

    // Get all selected profiles, or default to Controls Scope (ID 1) if none selected
    const profileIds = selectedProfileIds.length > 0 ? selectedProfileIds : [1]
    console.log('[Frontend] Will process profiles:', profileIds)

    try {
      // Process immediately using /summarize-document (not queued)
      for (let i = 0; i < profileIds.length; i++) {
        const profileId = profileIds[i]
        console.log(`[Frontend] Calling createSummarizationJob for profile ${profileId}`)
        await createSummarizationJob(id, profileId)
        console.log(`[Frontend] createSummarizationJob completed for profile ${profileId}`)
      }

      // Immediately refresh summaries since processing is immediate
      console.log('[Frontend] Fetching summaries...')
      await fetchSummaries()
      console.log('[Frontend] Summaries fetched')
    } catch (error) {
      console.error('[Frontend] Document summary error:', error)
      setError(error.message)
    } finally {
      // BUG FIX 3: Clear immediate processing state via JobContext (persists across tabs)
      console.log('[Frontend] FINALLY: Clearing immediateProcessing')
      clearImmediateProcessing(id)
      console.log('[Frontend] handleDocumentSummary END')
    }
  }

  const deleteSummary = async (summaryId) => {
    // Optimistically remove from UI state immediately - instant feedback
    setSummaries(prev => prev.filter(s => s.id !== summaryId))
    
    // Clear from expanded summaries if it was expanded
    setExpandedSummaries(prev => {
      const newState = { ...prev }
      delete newState[summaryId]
      return newState
    })
    
    try {
      await fetch(`/api/summaries?id=${summaryId}`, { method: 'DELETE' })
      // Silently succeed - UI already updated optimistically
    } catch (error) {
      console.error('Failed to delete summary:', error)
    }
  }

  const toggleProfileSelection = (profileId) => {
    setSelectedProfileIds(prev => {
      if (prev.includes(profileId)) {
        return prev.filter(id => id !== profileId)
      }
      return [...prev, profileId]
    })
  }

  const toggleSummaryExpand = (summaryId) => {
    // Only allow one expanded at a time - clicking new summary deselects current
    setExpandedSummaries(prev => {
      // If already expanded, collapse it; otherwise expand only this one
      if (prev[summaryId]) {
        return {}
      }
      return { [summaryId]: true }
    })
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center h-full">
        <Loader2 className="w-8 h-8 animate-spin text-primary-600" />
      </div>
    )
  }

  if (!document || error) {
    return (
      <div className="flex items-center justify-center h-full">
        <div className="text-center">
          <AlertCircle className="w-12 h-12 text-red-400 dark:text-red-500 mx-auto mb-3" />
          <p className="text-gray-600 dark:text-gray-400 font-medium">
            {error || 'Document not found'}
          </p>
        </div>
      </div>
    )
  }

  const processed = chunks.length > 0
  const allSummarized = chunks.length > 0 && chunks.every(c => c.summary)
  const selectedProfiles = profiles.filter(p => selectedProfileIds.includes(p.id))

  return (
    <div className="h-full flex flex-col">
      {/* Header */}
      <div className="bg-white dark:bg-gray-800 border-b border-gray-200 dark:border-gray-700 px-4 sm:px-6 py-4">
        <div className="flex flex-col lg:flex-row lg:items-start lg:justify-between gap-4">
          <div className="min-w-0 flex-1">
            <h1 className="text-lg sm:text-xl font-semibold text-gray-900 dark:text-gray-100 truncate">{document.filename}</h1>
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 mt-1 text-sm text-gray-500 dark:text-gray-400">
              <span>{document.total_pages} pages</span>
              <span>•</span>
              <span>Uploaded {new Date(document.upload_date).toLocaleDateString()}</span>
              {processed && (
                <>
                  <span>•</span>
                  <span>{chunks.length} chunks</span>
                  {images.length > 0 && (
                    <>
                      <span>•</span>
                      <span>{images.length} images</span>
                    </>
                  )}
                </>
              )}
              {summaries.length > 0 && (
                <>
                  <span>•</span>
                  <span>{summaries.length} doc summary(s)</span>
                </>
              )}
              {selectedProfiles.length > 0 && (
                <>
                  <span>•</span>
                  <div className="flex items-center">
                    {selectedProfiles.length === 1 ? (
                      <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-xs font-medium bg-purple-100 text-purple-700 dark:bg-purple-900/40 dark:text-purple-300 max-w-[120px] truncate" title={selectedProfiles[0].name}>
                        <Settings2 className="w-3 h-3 flex-shrink-0" />
                        <span className="truncate">{selectedProfiles[0].name}</span>
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-xs font-medium bg-purple-100 text-purple-700 dark:bg-purple-900/40 dark:text-purple-300" title={selectedProfiles.map(p => p.name).join(', ')}>
                        <Settings2 className="w-3 h-3 flex-shrink-0" />
                        {selectedProfiles.length} profiles
                      </span>
                    )}
                  </div>
                </>
              )}
            </div>
          </div>

          <div className="flex flex-col items-end gap-2">
            {/* Profile Selector Toggle - TOP */}
            {profiles.length > 0 && (
              <button
                onClick={() => setShowProfileSelector(!showProfileSelector)}
                className={`btn-secondary btn-xs gap-1 w-full justify-center ${selectedProfiles.length > 0 ? 'border-purple-300 bg-purple-50 dark:border-purple-700 dark:bg-purple-900/30' : ''}`}
                title="Select processing profiles"
              >
                <Settings2 className="w-3 h-3" />
                <span className="text-xs">
                  {selectedProfiles.length > 0
                    ? `${selectedProfiles.length} profile${selectedProfiles.length !== 1 ? 's' : ''}`
                    : 'profile'}
                </span>
              </button>
            )}

            {!processed ? (
              <button
                onClick={handleProcess}
                disabled={processing}
                className="btn-primary btn-xs gap-1 w-full justify-center"
              >
                {processing ? (
                  <>
                    <Loader2 className="w-3 h-3 animate-spin" />
                    <span className="text-xs">Processing...</span>
                  </>
                ) : (
                  <>
                    <Play className="w-3 h-3" />
                    <span className="text-xs">Process</span>
                  </>
                )}
              </button>
            ) : (
              <>
                {/* Document Summary button - MIDDLE */}
                <button
                  onClick={handleDocumentSummary}
                  disabled={docSummarizing}
                  className="btn-primary btn-xs gap-1 w-full justify-center bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-700 hover:to-indigo-700"
                  title="Extract matching sentences from all chunks, then generate ONE comprehensive summary"
                >
                  {docSummarizing ? (
                    <>
                      <Loader2 className="w-3 h-3 animate-spin" />
                      <span className="text-xs">Summarizing...</span>
                    </>
                  ) : (
                    <>
                      <BookOpen className="w-3 h-3" />
                      <span className="text-xs">Summarize</span>
                    </>
                  )}
                </button>
                {/* Reprocess button - BOTTOM */}
                <button
                  onClick={handleProcess}
                  disabled={processing}
                  className="btn-secondary btn-xs gap-1 w-full justify-center"
                >
                  {processing ? (
                    <>
                      <Loader2 className="w-3 h-3 animate-spin" />
                      <span className="text-xs">Re-processing...</span>
                    </>
                  ) : (
                    <>
                      <RefreshCw className="w-3 h-3" />
                      <span className="text-xs">Re-process</span>
                    </>
                  )}
                </button>
              </>
            )}
          </div>
        </div>

        {/* Profile Selector Dropdown - Multi-select */}
        {showProfileSelector && (
          <div className="mt-3 p-3 bg-gray-50 dark:bg-gray-800 rounded-lg border border-gray-200 dark:border-gray-700 w-full max-w-full">
            <div className="flex items-center justify-between mb-2">
              <div>
                <h3 className="text-sm font-medium text-gray-700 dark:text-gray-300">Select Profiles</h3>
                <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
                  Select multiple profiles to create one summary per profile
                </p>
              </div>
              <button
                onClick={() => setShowProfileSelector(false)}
                className="text-gray-400 hover:text-gray-600 dark:hover:text-gray-300"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2">
              {profiles.map(profile => (
                <label
                  key={profile.id}
                  className={`flex items-start gap-1.5 p-1.5 rounded border cursor-pointer transition-colors ${
                    selectedProfileIds.includes(profile.id)
                      ? 'bg-purple-50 dark:bg-purple-900/30 border-purple-200 dark:border-purple-700'
                      : 'bg-white dark:bg-gray-700 border-gray-200 dark:border-gray-600 hover:border-gray-300 dark:hover:border-gray-500'
                  }`}
                >
                  <input
                    type="checkbox"
                    checked={selectedProfileIds.includes(profile.id)}
                    onChange={() => toggleProfileSelection(profile.id)}
                    className="w-3.5 h-3.5 text-purple-600 rounded mt-0.5 flex-shrink-0"
                  />
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-1">
                      <span className="font-medium text-gray-900 dark:text-gray-100 text-xs truncate">{profile.name}</span>
                    </div>
                    {profile.description && (
                      <p className="text-[10px] text-gray-500 dark:text-gray-400 mt-0.5 line-clamp-1">{profile.description}</p>
                    )}
                    <div className="flex flex-wrap gap-0.5 mt-0.5">
                      {profile.emphasize_keywords && (
                        <span className="inline-flex items-center px-1 py-0 rounded text-[9px] bg-green-100 dark:bg-green-900/50 text-green-700 dark:text-green-300">
                          + {profile.emphasize_keywords.split(',')[0]}{profile.emphasize_keywords.includes(',') ? '...' : ''}
                        </span>
                      )}
                      {profile.omit_keywords && (
                        <span className="inline-flex items-center px-1 py-0 rounded text-[9px] bg-red-100 dark:bg-red-900/50 text-red-700 dark:text-red-300">
                          - {profile.omit_keywords.split(',')[0]}{profile.omit_keywords.includes(',') ? '...' : ''}
                        </span>
                      )}
                    </div>
                  </div>
                </label>
              ))}
            </div>

            {selectedProfiles.length > 0 && (
              <div className="mt-2 pt-2 border-t border-gray-200 dark:border-gray-600">
                <p className="text-xs text-gray-600 dark:text-gray-400 truncate">
                  <span className="font-medium">{selectedProfiles.length} selected:</span>{' '}
                  {selectedProfiles.map(p => p.name).join(', ')}
                </p>
              </div>
            )}
          </div>
        )}

        {/* Progress Bar */}
        {progress.show && (
          <div className="mt-4">
            <ProgressBar 
              progress={progress.percent} 
              message={progress.message}
              isComplete={progress.isComplete}
            />
          </div>
        )}

        {/* Local Job Status */}
        {isJobActive && documentJob && (
          <div className="mt-4 p-4 bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 rounded-lg message-box info">
            <div className="flex items-center justify-between mb-2">
              <div className="flex items-center gap-2">
                <Loader2 className="w-4 h-4 animate-spin text-blue-500 dark:text-blue-400" />
                <span className="text-sm font-medium text-blue-900 dark:text-blue-300">
                  {documentJob.status === 'queued' ? 'Queued' : 
                   documentJob.phase === 'summarizing' ? 'Summarizing...' : 
                   documentJob.phase === 'extracting' ? 'Extracting...' :
                   documentJob.current_chunk >= documentJob.total_chunks ? 'Summarizing...' : 'Processing...'}
                  {documentJob.current_chunk > 0 && (
                    <> {documentJob.current_chunk} of {documentJob.total_chunks}</>
                  )}
                </span>
              </div>
              <div className="flex items-center gap-2">
                <span className="text-xs text-blue-600 dark:text-blue-400">
                  {documentJob.progress}%
                </span>
                <button
                  onClick={handleCancelSummarization}
                  className="flex items-center gap-1 px-2 py-1 text-xs font-medium text-red-600 dark:text-red-300 bg-red-50 dark:bg-red-900/30 hover:bg-red-100 dark:hover:bg-red-900/50 rounded transition-colors"
                  title="Cancel summarization"
                >
                  <XOctagon className="w-3 h-3" />
                  Cancel
                </button>
              </div>
            </div>
            
            {/* Progress bar */}
            <div className="w-full bg-blue-200 dark:bg-blue-800 rounded-full h-2 mb-3">
              <div 
                className="bg-blue-600 dark:bg-blue-500 h-2 rounded-full transition-all duration-300"
                style={{ width: `${documentJob.progress}%` }}
              />
            </div>
            
            {/* Current section */}
            {documentJob.current_section && (
              <p className="text-xs text-blue-700 dark:text-blue-400">
                Current: {documentJob.current_section}
              </p>
            )}
          </div>
        )}

        {/* Immediate Processing Status - Shows actual progress with blue theme */}
        {immediateProcessing && !isJobActive && (
          <div className="mt-4 p-4 bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 rounded-lg message-box info">
            <div className="flex items-center justify-between mb-2">
              <div className="flex items-center gap-2">
                <Loader2 className="w-4 h-4 animate-spin text-blue-500 dark:text-blue-400" />
                <span className="text-sm font-medium text-blue-900 dark:text-blue-300">
                  {/* Always show current profile - from progress or fallback to first selected */}
                  {immediateProgress?.current_profile ? (
                    <>
                      {immediateProgress?.current_step === 'preparing' ? `Preparing ${immediateProgress.current_profile}...` :
                       immediateProgress?.current_step === 'summarizing' ? `Summarizing with ${immediateProgress.current_profile}...` :
                       `Processing ${immediateProgress.current_profile}...`}
                    </>
                  ) : selectedProfiles.length > 0 ? (
                    `Processing ${selectedProfiles[0].name}...`
                  ) : (
                    'Processing...'
                  )}
                  {immediateProgress?.total_profiles > 1 && (
                    <span className="ml-1 text-blue-600 dark:text-blue-400">
                      ({immediateProgress?.current_profile_index + 1 || 1} of {immediateProgress?.total_profiles})
                    </span>
                  )}
                </span>
              </div>
              <div className="flex items-center gap-2 flex-shrink-0 ml-2">
                {immediateProgress?.progress !== null && immediateProgress?.progress !== undefined && (
                  <span className="text-xs text-blue-600 dark:text-blue-400">
                    {immediateProgress?.progress}%
                  </span>
                )}
                <button
                  onClick={handleCancelSummarization}
                  className="flex items-center gap-1 px-2 py-1 text-xs font-medium text-red-600 dark:text-red-300 bg-red-50 dark:bg-red-900/30 hover:bg-red-100 dark:hover:bg-red-900/50 rounded transition-colors"
                  title="Cancel summarization"
                >
                  <XOctagon className="w-3 h-3" />
                  Cancel
                </button>
              </div>
            </div>

            {/* Progress bar with actual progress */}
            <div className="w-full bg-blue-200 dark:bg-blue-800 rounded-full h-2 mb-2 overflow-hidden">
              <div
                className="bg-blue-600 dark:bg-blue-500 h-2 rounded-full transition-all duration-300"
                style={{ width: `${immediateProgress?.progress || 0}%` }}
              />
            </div>

            {/* Show queued profiles */}
            {immediateProgress?.queued_profiles?.length > 0 && (
              <p className="text-xs text-blue-600 dark:text-blue-400 mt-1">
                Queued: {immediateProgress.queued_profiles.join(', ')}
              </p>
            )}

            {/* Current step description with inline streaming - ONE LINE */}
            <p className="text-xs text-blue-600 dark:text-blue-400 flex items-center gap-2 whitespace-nowrap overflow-hidden">
              <span className="flex-shrink-0">
                {immediateProgress?.current_step === 'preparing' ? `Loading profile and preparing document${immediateProgress?.current_profile ? ` for ${immediateProgress.current_profile}` : ''}...` :
                 immediateProgress?.current_step === 'summarizing' ? `Generating summary using ${immediateProgress?.current_profile || 'profile'}...` :
                 'Processing document content...'}
              </span>
              {immediateProgress?.preview && (
                <span className="font-mono truncate flex-1 min-w-0">
                  {immediateProgress.preview}
                  <span className="animate-pulse">▌</span>
                </span>
              )}
            </p>
          </div>
        )}

        {error && (
          <div className="mt-4 p-3 bg-red-50 dark:bg-red-900/20 text-red-700 dark:text-red-300 border border-red-200 dark:border-red-700 rounded-lg text-sm flex items-center gap-2 message-box error">
            <AlertCircle className="w-4 h-4" />
            {error}
          </div>
        )}
      </div>

      {/* Content */}
      {processed ? (
        <>
          {/* Tabs */}
          <div className="bg-white border-b border-gray-200 px-6">
            <div className="flex gap-6">
              <button
                onClick={() => setActiveTab('chunks')}
                className={`py-3 text-sm font-medium border-b-2 transition-colors flex items-center gap-2 ${
                  activeTab === 'chunks'
                    ? 'border-primary-600 text-primary-600'
                    : 'border-transparent text-gray-500 hover:text-gray-700'
                }`}
              >
                <FileText className="w-4 h-4" />
                Chunks ({chunks.length})
              </button>
              {images.length > 0 && (
                <button
                  onClick={() => setActiveTab('images')}
                  className={`py-3 text-sm font-medium border-b-2 transition-colors flex items-center gap-2 ${
                    activeTab === 'images'
                      ? 'border-primary-600 text-primary-600'
                      : 'border-transparent text-gray-500 hover:text-gray-700'
                  }`}
                >
                  <ImageIcon className="w-4 h-4" />
                  Images ({images.length})
                </button>
              )}
              <button
                onClick={() => setActiveTab('summaries')}
                className={`py-3 text-sm font-medium border-b-2 transition-colors flex items-center gap-2 ${
                  activeTab === 'summaries'
                    ? 'border-primary-600 text-primary-600'
                    : 'border-transparent text-gray-500 hover:text-gray-700'
                }`}
              >
                <BookOpen className="w-4 h-4" />
                Doc Summaries ({summaries.length})
              </button>
            </div>
          </div>

          {/* Tab Content */}
          <div className="flex-1 overflow-hidden">
            {activeTab === 'chunks' && (
              <ChunkViewer chunks={chunks} onRefresh={fetchDocument} />
            )}
            {activeTab === 'images' && (
              <ImageViewer images={images} />
            )}
            {activeTab === 'summaries' && (
              <div className="h-full flex">
                {/* Left sidebar - Profile list */}
                <div className="w-64 bg-gray-50 dark:bg-gray-800 border-r border-gray-200 dark:border-gray-700 flex flex-col">
                  <div className="p-4 border-b border-gray-200 dark:border-gray-700">
                    <h3 className="font-medium text-gray-900 dark:text-gray-100">Profiles</h3>
                    <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                      {summaries.length} summary{summaries.length !== 1 ? 'ies' : 'y'} available
                    </p>
                  </div>
                  
                  <div className="flex-1 overflow-y-auto p-2 space-y-1">
                    {summaries.length === 0 ? (
                      <div className="p-4 text-center text-sm text-gray-500 dark:text-gray-400">
                        No summaries yet
                      </div>
                    ) : (
                      summaries.map(summary => (
                        <SummarySidebarButton
                          key={summary.id}
                          summary={summary}
                          isExpanded={expandedSummaries[summary.id]}
                          onClick={toggleSummaryExpand}
                        />
                      ))
                    )}
                  </div>
                  
                  {/* Create new summary button - extraction-first doesn't require chunk summaries */}
                  <div className="p-3 border-t border-gray-200 dark:border-gray-700">
                    <button
                      onClick={handleDocumentSummary}
                      disabled={docSummarizing}
                      className="w-full btn-primary gap-2 text-sm justify-center bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-700 hover:to-indigo-700"
                    >
                      {docSummarizing ? (
                        <>
                          <Loader2 className="w-4 h-4 animate-spin" />
                          {documentJob?.phase === 'extracting' ? 'Extracting...' : 'Summarizing...'}
                        </>
                      ) : (
                        <>
                          <BookOpen className="w-4 h-4" />
                          New Summary
                        </>
                      )}
                    </button>
                    {/* Cancel button shown when job is active */}
                    {docSummarizing && (
                      <button
                        onClick={handleCancelSummarization}
                        className="w-full mt-2 flex items-center justify-center gap-1.5 px-3 py-1.5 text-xs font-medium text-red-600 bg-red-50 hover:bg-red-100 dark:bg-red-900/30 dark:hover:bg-red-900/50 rounded transition-colors"
                      >
                        <XOctagon className="w-3.5 h-3.5" />
                        Cancel
                      </button>
                    )}
                    <p className="text-[10px] text-gray-500 dark:text-gray-400 text-center mt-2">
                      Extracts matching sentences first, then summarizes
                    </p>
                  </div>
                </div>
                
                {/* Right content area */}
                <div className="flex-1 overflow-y-auto p-6">
                  {summaries.length === 0 ? (
                    <div className="text-center py-12">
                      <BookOpen className="w-12 h-12 text-gray-300 dark:text-gray-600 mx-auto mb-4" />
                      <h3 className="text-lg font-medium text-gray-900 dark:text-gray-100 mb-2">No Document Summaries Yet</h3>
                      <p className="text-gray-500 dark:text-gray-400 max-w-md mx-auto mb-2">
                        <strong className="text-purple-600 dark:text-purple-400">Extraction-First Summarization</strong>
                      </p>
                      <p className="text-gray-500 dark:text-gray-400 max-w-md mx-auto">
                        Click "New Summary" in the sidebar to extract matching sentences from all chunks using your selected profile, then generate ONE comprehensive summary covering all extractions.
                      </p>
                    </div>
                  ) : (
                    <SummaryContentView 
                      summaries={summaries}
                      expandedSummaries={expandedSummaries}
                      onToggleExpand={toggleSummaryExpand}
                      onDelete={deleteSummary}
                    />
                  )}
                </div>
              </div>
            )}
          </div>
        </>
      ) : (
        <div className="flex-1 flex items-center justify-center">
          <div className="text-center">
            <div className="w-16 h-16 bg-gray-100 rounded-full flex items-center justify-center mx-auto mb-4">
              <Play className="w-8 h-8 text-gray-400" />
            </div>
            <h3 className="text-lg font-semibold text-gray-900 mb-1">Ready to Process</h3>
            <p className="text-gray-500 max-w-sm">
              Click "Process Document" to extract sections, images, and prepare for summarization.
            </p>
          </div>
        </div>
      )}
    </div>
  )
}

export default DocumentViewer
