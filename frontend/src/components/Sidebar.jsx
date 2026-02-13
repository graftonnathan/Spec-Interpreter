import { useEffect, useState, useCallback, useRef } from 'react'
import { NavLink, useNavigate } from 'react-router-dom'
import { 
  FileText, 
  Upload, 
  Settings, 
  ChevronRight,
  Loader2,
  Plus,
  Trash2,
  CheckCircle,
  AlertCircle,
  X,
  UploadCloud,
  RefreshCw,
  Edit2,
  Check,
  XCircle
} from 'lucide-react'

function Sidebar({ onUploadClick, refreshTrigger }) {
  const [documents, setDocuments] = useState([])
  const [loading, setLoading] = useState(true)
  const [hoveredDoc, setHoveredDoc] = useState(null)
  const [isDragging, setIsDragging] = useState(false)
  const [uploadQueue, setUploadQueue] = useState([])
  const [showUploadPanel, setShowUploadPanel] = useState(false)
  const [editingDoc, setEditingDoc] = useState(null)
  const [editName, setEditName] = useState('')
  const [isRenaming, setIsRenaming] = useState(false)
  const navigate = useNavigate()
  const dragCounter = useRef(0)
  const editInputRef = useRef(null)

  useEffect(() => {
    fetchDocuments()
  }, [refreshTrigger])

  const fetchDocuments = async () => {
    try {
      const response = await fetch('/api/documents')
      const data = await response.json()
      setDocuments(data)
    } catch (error) {
      console.error('Failed to fetch documents:', error)
    } finally {
      setLoading(false)
    }
  }

  const deleteDocument = async (e, docId) => {
    e.preventDefault()
    e.stopPropagation()
    
    try {
      const response = await fetch(`/api/documents/${docId}`, {
        method: 'DELETE'
      })
      
      if (response.ok) {
        setDocuments(documents.filter(d => d.id !== docId))
        // If we're viewing the deleted doc, navigate home
        if (window.location.pathname.includes(`/document/${docId}`)) {
          navigate('/')
        }
      } else {
        alert('Failed to delete document')
      }
    } catch (error) {
      console.error('Delete error:', error)
      alert('Error deleting document')
    }
  }

  // Start editing a document name
  const startRename = (e, doc) => {
    e.preventDefault()
    e.stopPropagation()
    setEditingDoc(doc.id)
    setEditName(doc.filename.replace(/\.pdf$/i, ''))
    setTimeout(() => {
      editInputRef.current?.focus()
      editInputRef.current?.select()
    }, 0)
  }

  // Cancel rename
  const cancelRename = (e) => {
    e?.preventDefault()
    e?.stopPropagation()
    setEditingDoc(null)
    setEditName('')
  }

  // Submit rename
  const submitRename = async (e) => {
    e.preventDefault()
    e.stopPropagation()
    
    if (!editName.trim()) {
      cancelRename()
      return
    }

    setIsRenaming(true)
    try {
      const response = await fetch(`/api/documents/${editingDoc}/rename`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ new_filename: editName.trim() })
      })

      if (response.ok) {
        const result = await response.json()
        // Update the document in the list
        setDocuments(prev => prev.map(d => 
          d.id === editingDoc ? result.document : d
        ))
        setEditingDoc(null)
        setEditName('')
      } else {
        const error = await response.json()
        alert(error.detail || 'Failed to rename document')
      }
    } catch (error) {
      console.error('Rename error:', error)
      alert('Error renaming document')
    } finally {
      setIsRenaming(false)
    }
  }

  // Handle key press in rename input
  const handleRenameKeyDown = (e) => {
    if (e.key === 'Enter') {
      submitRename(e)
    } else if (e.key === 'Escape') {
      cancelRename(e)
    }
  }

  // Drag and drop handlers with proper counter for nested elements
  const handleDragEnter = useCallback((e) => {
    e.preventDefault()
    e.stopPropagation()
    dragCounter.current++
    if (e.dataTransfer.types.includes('Files')) {
      setIsDragging(true)
    }
  }, [])

  const handleDragOver = useCallback((e) => {
    e.preventDefault()
    e.stopPropagation()
  }, [])

  const handleDragLeave = useCallback((e) => {
    e.preventDefault()
    e.stopPropagation()
    dragCounter.current--
    if (dragCounter.current === 0) {
      setIsDragging(false)
    }
  }, [])

  const handleDrop = useCallback(async (e) => {
    e.preventDefault()
    e.stopPropagation()
    setIsDragging(false)
    dragCounter.current = 0
    
    const files = Array.from(e.dataTransfer.files)
    const pdfFiles = files.filter(f => f.type === 'application/pdf' || f.name.toLowerCase().endsWith('.pdf'))
    
    if (pdfFiles.length === 0) {
      alert('Please drop PDF files only')
      return
    }
    
    // Add all files to upload queue
    const newUploads = pdfFiles.map(file => ({
      id: `${Date.now()}_${file.name}`,
      filename: file.name,
      file: file,
      status: 'pending',
      progress: 0,
      error: null,
      docId: null
    }))
    
    setUploadQueue(prev => [...prev, ...newUploads])
    setShowUploadPanel(true)
    
    // Process uploads in parallel (up to 3 at a time)
    processUploadQueue(newUploads)
  }, [])

  const processUploadQueue = async (filesToUpload) => {
    const concurrencyLimit = 3
    const executing = []
    
    for (const upload of filesToUpload) {
      const promise = uploadFile(upload).finally(() => {
        const index = executing.indexOf(promise)
        if (index > -1) executing.splice(index, 1)
      })
      
      executing.push(promise)
      
      if (executing.length >= concurrencyLimit) {
        await Promise.race(executing)
      }
    }
    
    await Promise.all(executing)
  }

  const uploadFile = async (uploadItem) => {
    // Update status to uploading
    setUploadQueue(prev => prev.map(u => 
      u.id === uploadItem.id ? { ...u, status: 'uploading' } : u
    ))
    
    const formData = new FormData()
    formData.append('file', uploadItem.file)

    try {
      const response = await fetch('/api/documents/upload', {
        method: 'POST',
        body: formData
      })

      if (!response.ok) {
        const data = await response.json()
        throw new Error(data.detail || `Upload failed (HTTP ${response.status})`)
      }

      const result = await response.json()
      
      // Update status to complete
      setUploadQueue(prev => prev.map(u => 
        u.id === uploadItem.id ? { ...u, status: 'complete', docId: result.id, progress: 100 } : u
      ))
      
      // Refresh document list
      await fetchDocuments()
      
    } catch (err) {
      console.error('Upload error:', err)
      setUploadQueue(prev => prev.map(u => 
        u.id === uploadItem.id ? { ...u, status: 'error', error: err.message } : u
      ))
    }
  }

  const clearUpload = (uploadId) => {
    setUploadQueue(prev => prev.filter(u => u.id !== uploadId))
  }

  const clearAllComplete = () => {
    setUploadQueue(prev => prev.filter(u => u.status === 'uploading' || u.status === 'pending'))
  }

  const retryUpload = (uploadItem) => {
    // Reset status and retry
    setUploadQueue(prev => prev.map(u => 
      u.id === uploadItem.id ? { ...u, status: 'pending', error: null, progress: 0 } : u
    ))
    
    // Retry after a short delay
    setTimeout(() => uploadFile(uploadItem), 100)
  }

  const navigateToDoc = (docId) => {
    if (docId) {
      navigate(`/document/${docId}`)
    }
  }

  // Calculate upload stats
  const pendingCount = uploadQueue.filter(u => u.status === 'pending').length
  const uploadingCount = uploadQueue.filter(u => u.status === 'uploading').length
  const completeCount = uploadQueue.filter(u => u.status === 'complete').length
  const errorCount = uploadQueue.filter(u => u.status === 'error').length
  const totalActive = uploadQueue.length

  return (
    <aside 
      className={`w-72 bg-white border-r border-gray-200 flex flex-col transition-colors relative ${
        isDragging ? 'bg-primary-50 border-primary-300' : ''
      }`}
      onDragEnter={handleDragEnter}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
    >
      {/* Header */}
      <div className="p-4 border-b border-gray-200">
        <div className="flex items-center gap-2 mb-4">
          <div className="w-8 h-8 bg-primary-600 rounded-lg flex items-center justify-center">
            <FileText className="w-5 h-5 text-white" />
          </div>
          <h1 className="text-lg font-bold text-gray-900">Spec Interpreter</h1>
        </div>
        
        <button
          onClick={onUploadClick}
          className="w-full btn-primary gap-2"
        >
          <Plus className="w-4 h-4" />
          Upload PDF
        </button>
        
        <p className="text-xs text-gray-400 mt-2 text-center">
          or drag & drop PDFs here
        </p>
      </div>

      {/* Drag Overlay */}
      {isDragging && (
        <div className="absolute inset-0 bg-primary-500/10 border-2 border-dashed border-primary-500 m-2 rounded-lg flex items-center justify-center z-20 pointer-events-none">
          <div className="text-center">
            <UploadCloud className="w-16 h-16 text-primary-500 mx-auto mb-3" />
            <p className="text-primary-700 font-medium text-lg">Drop PDF files here</p>
            <p className="text-primary-600 text-sm mt-1">Multiple files supported</p>
          </div>
        </div>
      )}

      {/* Document List */}
      <div className="flex-1 overflow-y-auto py-2">
        {/* Upload Status Panel */}
        {totalActive > 0 && (
          <div className="mx-2 mb-3 bg-gray-50 rounded-lg border border-gray-200 overflow-hidden">
            <div 
              className="px-3 py-2 bg-gray-100 border-b border-gray-200 flex items-center justify-between cursor-pointer"
              onClick={() => setShowUploadPanel(!showUploadPanel)}
            >
              <div className="flex items-center gap-2">
                {uploadingCount > 0 ? (
                  <Loader2 className="w-4 h-4 animate-spin text-primary-600" />
                ) : errorCount > 0 ? (
                  <AlertCircle className="w-4 h-4 text-red-500" />
                ) : (
                  <CheckCircle className="w-4 h-4 text-green-500" />
                )}
                <span className="text-sm font-medium text-gray-700">
                  {uploadingCount > 0 
                    ? `Uploading ${uploadingCount} file(s)...` 
                    : errorCount > 0 
                      ? `${completeCount} done, ${errorCount} failed`
                      : `${completeCount} file(s) uploaded`}
                </span>
              </div>
              <div className="flex items-center gap-2">
                {completeCount > 0 && completeCount === totalActive && (
                  <button
                    onClick={(e) => {
                      e.stopPropagation()
                      clearAllComplete()
                    }}
                    className="text-xs text-gray-500 hover:text-gray-700"
                  >
                    Clear
                  </button>
                )}
                {showUploadPanel ? (
                  <ChevronRight className="w-4 h-4 text-gray-400 rotate-90" />
                ) : (
                  <ChevronRight className="w-4 h-4 text-gray-400" />
                )}
              </div>
            </div>
            
            {showUploadPanel && (
              <div className="max-h-48 overflow-y-auto">
                {uploadQueue.map((upload) => (
                  <div 
                    key={upload.id} 
                    className={`px-3 py-2 border-b border-gray-100 last:border-b-0 flex items-center gap-2 ${
                      upload.status === 'error' ? 'bg-red-50' : ''
                    }`}
                  >
                    {upload.status === 'uploading' && (
                      <Loader2 className="w-4 h-4 animate-spin text-primary-600 flex-shrink-0" />
                    )}
                    {upload.status === 'complete' && (
                      <CheckCircle className="w-4 h-4 text-green-500 flex-shrink-0" />
                    )}
                    {upload.status === 'error' && (
                      <AlertCircle className="w-4 h-4 text-red-500 flex-shrink-0" />
                    )}
                    {upload.status === 'pending' && (
                      <div className="w-4 h-4 rounded-full border-2 border-gray-300 flex-shrink-0" />
                    )}
                    
                    <div className="flex-1 min-w-0">
                      <p className="text-sm text-gray-700 truncate">{upload.filename}</p>
                      {upload.status === 'error' && upload.error && (
                        <p className="text-xs text-red-600 truncate">{upload.error}</p>
                      )}
                      {upload.status === 'uploading' && (
                        <div className="w-full bg-gray-200 rounded-full h-1 mt-1">
                          <div className="bg-primary-600 h-1 rounded-full animate-pulse w-3/4"></div>
                        </div>
                      )}
                    </div>
                    
                    <div className="flex items-center gap-1">
                      {upload.status === 'complete' && upload.docId && (
                        <button
                          onClick={() => navigateToDoc(upload.docId)}
                          className="p-1 text-primary-600 hover:bg-primary-100 rounded"
                          title="Open document"
                        >
                          <ChevronRight className="w-4 h-4" />
                        </button>
                      )}
                      {upload.status === 'error' && (
                        <button
                          onClick={() => retryUpload(upload)}
                          className="p-1 text-gray-500 hover:text-primary-600 hover:bg-gray-200 rounded"
                          title="Retry upload"
                        >
                          <RefreshCw className="w-4 h-4" />
                        </button>
                      )}
                      {(upload.status === 'complete' || upload.status === 'error') && (
                        <button
                          onClick={() => clearUpload(upload.id)}
                          className="p-1 text-gray-400 hover:text-red-600 hover:bg-red-50 rounded"
                          title="Remove from list"
                        >
                          <X className="w-4 h-4" />
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
        
        <div className="px-4 py-2 text-xs font-semibold text-gray-500 uppercase tracking-wider flex items-center justify-between">
          <span>Documents ({documents.length})</span>
        </div>
        
        {loading ? (
          <div className="flex items-center justify-center py-8">
            <Loader2 className="w-5 h-5 animate-spin text-gray-400" />
          </div>
        ) : documents.length === 0 ? (
          <div className="px-4 py-8 text-center">
            <FileText className="w-10 h-10 text-gray-200 mx-auto mb-3" />
            <p className="text-sm text-gray-500 dark:text-gray-400">No documents yet</p>
            <p className="text-xs text-gray-400 dark:text-gray-500 mt-1 mb-4">Upload a PDF to get started</p>
            <button
              onClick={onUploadClick}
              className="btn-primary btn-sm gap-1.5"
            >
              <Plus className="w-3.5 h-3.5" />
              Upload PDF
            </button>
          </div>
        ) : (
          <nav className="space-y-1 px-2">
            {documents.map((doc) => (
              <div
                key={doc.id}
                className="relative group"
                onMouseEnter={() => setHoveredDoc(doc.id)}
                onMouseLeave={() => setHoveredDoc(null)}
              >
                {editingDoc === doc.id ? (
                  // Inline rename form
                  <div className="sidebar-item active flex items-center gap-2 py-2">
                    <FileText className="w-4 h-4 flex-shrink-0 text-gray-400" />
                    <input
                      ref={editInputRef}
                      type="text"
                      value={editName}
                      onChange={(e) => setEditName(e.target.value)}
                      onKeyDown={handleRenameKeyDown}
                      disabled={isRenaming}
                      className="flex-1 min-w-0 text-sm bg-transparent border-b border-primary-500 focus:outline-none px-1"
                      placeholder="Enter name..."
                    />
                    <div className="flex items-center gap-1">
                      <button
                        onClick={submitRename}
                        disabled={isRenaming}
                        className="p-1 text-green-600 hover:bg-green-50 rounded"
                        title="Save"
                      >
                        {isRenaming ? (
                          <Loader2 className="w-3.5 h-3.5 animate-spin" />
                        ) : (
                          <Check className="w-3.5 h-3.5" />
                        )}
                      </button>
                      <button
                        onClick={cancelRename}
                        disabled={isRenaming}
                        className="p-1 text-gray-400 hover:text-red-600 hover:bg-red-50 rounded"
                        title="Cancel"
                      >
                        <XCircle className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                ) : (
                  // Normal document link
                  <>
                    <NavLink
                      to={`/document/${doc.id}`}
                      className={({ isActive }) => 
                        `sidebar-item ${isActive ? 'active' : ''}`
                      }
                    >
                      <FileText className="w-4 h-4 flex-shrink-0" />
                      <span className="truncate flex-1">{doc.filename}</span>
                      <ChevronRight className="w-4 h-4 text-gray-400" />
                    </NavLink>
                    
                    {/* Action buttons - visible on hover */}
                    <div
                      className={`
                        absolute right-2 top-1/2 -translate-y-1/2
                        flex items-center gap-1
                        transition-all duration-200
                        ${hoveredDoc === doc.id ? 'opacity-100 pointer-events-auto' : 'opacity-0 pointer-events-none'}
                      `}
                    >
                      <button
                        onClick={(e) => startRename(e, doc)}
                        className="p-1.5 rounded-md bg-blue-50 text-blue-600 hover:bg-blue-100"
                        title="Rename document"
                      >
                        <Edit2 className="w-3.5 h-3.5" />
                      </button>
                      <button
                        onClick={(e) => deleteDocument(e, doc.id)}
                        className="p-1.5 rounded-md bg-red-50 text-red-600 hover:bg-red-100"
                        title="Delete document"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </>
                )}
              </div>
            ))}
          </nav>
        )}
      </div>

      {/* Footer */}
      <div className="p-4 border-t border-gray-200">
        <NavLink
          to="/settings"
          className={({ isActive }) => 
            `sidebar-item ${isActive ? 'active' : ''}`
          }
        >
          <Settings className="w-4 h-4" />
          Settings
        </NavLink>
      </div>
    </aside>
  )
}

export default Sidebar
