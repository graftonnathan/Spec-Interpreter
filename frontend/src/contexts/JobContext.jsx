import React, { createContext, useContext, useState, useEffect, useCallback } from 'react'

const JobContext = createContext(null)

export function JobProvider({ children }) {
  const [activeJobs, setActiveJobs] = useState([])
  const [isPolling, setIsPolling] = useState(false)

  // Fetch active jobs from the server
  const fetchActiveJobs = useCallback(async () => {
    try {
      const response = await fetch('/api/jobs/active')
      if (response.ok) {
        const jobs = await response.json()
        setActiveJobs(jobs)
      }
    } catch (error) {
      console.error('Failed to fetch active jobs:', error)
    }
  }, [])

  // Start polling for active jobs
  useEffect(() => {
    // Initial fetch
    fetchActiveJobs()
    
    // Poll every 3 seconds
    const interval = setInterval(fetchActiveJobs, 3000)
    setIsPolling(true)
    
    return () => {
      clearInterval(interval)
      setIsPolling(false)
    }
  }, [fetchActiveJobs])

  // Get job by ID
  const getJob = useCallback(async (jobId) => {
    try {
      const response = await fetch(`/api/jobs/${jobId}`)
      if (response.ok) {
        return await response.json()
      }
    } catch (error) {
      console.error('Failed to fetch job:', error)
    }
    return null
  }, [])

  // Cancel a job
  const cancelJob = useCallback(async (jobId) => {
    try {
      const response = await fetch(`/api/jobs/${jobId}/cancel`, { method: 'POST' })
      if (response.ok) {
        // Refresh jobs list
        await fetchActiveJobs()
        return true
      }
    } catch (error) {
      console.error('Failed to cancel job:', error)
    }
    return false
  }, [fetchActiveJobs])

  // Create a new summarization job
  const createSummarizationJob = useCallback(async (documentId, profileId = null) => {
    try {
      const url = profileId 
        ? `/api/documents/${documentId}/summarize-all?profile_id=${profileId}`
        : `/api/documents/${documentId}/summarize-all`
      
      const response = await fetch(url, { method: 'POST' })
      if (response.ok) {
        const data = await response.json()
        // Refresh jobs list immediately
        await fetchActiveJobs()
        return data
      }
    } catch (error) {
      console.error('Failed to create summarization job:', error)
    }
    return null
  }, [fetchActiveJobs])

  // Get the most recent active job for a document
  const getDocumentJob = useCallback((documentId) => {
    return activeJobs.find(job => job.document_id === parseInt(documentId))
  }, [activeJobs])

  // Check if a document has an active job
  const hasActiveJob = useCallback((documentId) => {
    return activeJobs.some(job => 
      job.document_id === parseInt(documentId) && 
      ['queued', 'running'].includes(job.status)
    )
  }, [activeJobs])

  const value = {
    activeJobs,
    isPolling,
    fetchActiveJobs,
    getJob,
    cancelJob,
    createSummarizationJob,
    getDocumentJob,
    hasActiveJob
  }

  return (
    <JobContext.Provider value={value}>
      {children}
    </JobContext.Provider>
  )
}

export function useJobs() {
  const context = useContext(JobContext)
  if (!context) {
    throw new Error('useJobs must be used within a JobProvider')
  }
  return context
}

export default JobContext
