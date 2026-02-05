import { useState } from 'react'
import { 
  ChevronDown, 
  ChevronRight, 
  Loader2, 
  RefreshCw,
  FileText,
  Sparkles,
  Ban
} from 'lucide-react'

function ChunkViewer({ chunks, onRefresh }) {
  const [expandedChunks, setExpandedChunks] = useState(new Set())
  const [summarizingId, setSummarizingId] = useState(null)

  const toggleChunk = (id) => {
    setExpandedChunks(prev => {
      const next = new Set(prev)
      if (next.has(id)) {
        next.delete(id)
      } else {
        next.add(id)
      }
      return next
    })
  }

  const handleSummarize = async (chunkId) => {
    setSummarizingId(chunkId)
    try {
      const response = await fetch(`/api/chunks/${chunkId}/summarize`, {
        method: 'POST'
      })
      if (response.ok) {
        onRefresh()
      }
    } catch (error) {
      console.error('Failed to summarize:', error)
    } finally {
      setSummarizingId(null)
    }
  }

  return (
    <div className="h-full overflow-y-auto p-6">
      <div className="max-w-4xl mx-auto space-y-4">
        {chunks.map((chunk, index) => {
          const isExpanded = expandedChunks.has(chunk.id)
          const hasSummary = !!chunk.summary
          const isSkipped = chunk.is_skipped === 1

          return (
            <div 
              key={chunk.id} 
              className={`card overflow-hidden ${isSkipped ? 'border-red-200 bg-red-50/30' : ''}`}
            >
              {/* Header */}
              <button
                onClick={() => toggleChunk(chunk.id)}
                className="w-full flex items-center gap-3 p-4 hover:bg-gray-50 transition-colors text-left"
              >
                {isExpanded ? (
                  <ChevronDown className="w-5 h-5 text-gray-400" />
                ) : (
                  <ChevronRight className="w-5 h-5 text-gray-400" />
                )}
                
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-3 flex-wrap">
                    <h3 className="font-medium text-gray-900 truncate">
                      {chunk.title || chunk.section_title || `Section ${index + 1}`}
                    </h3>
                    {isSkipped ? (
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-red-100 text-red-700">
                        <Ban className="w-3 h-3" />
                        Skipped
                      </span>
                    ) : hasSummary ? (
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-green-100 text-green-700">
                        <Sparkles className="w-3 h-3" />
                        Summarized
                      </span>
                    ) : null}
                  </div>
                  <p className="text-sm text-gray-500 mt-0.5">
                    Pages {chunk.page_start}-{chunk.page_end} • {chunk.content.length.toLocaleString()} characters
                    {chunk.section_title && chunk.title && chunk.title !== chunk.section_title && (
                      <span className="text-xs text-gray-400 ml-2">Original: {chunk.section_title}</span>
                    )}
                  </p>
                </div>
              </button>

              {/* Content */}
              {isExpanded && (
                <div className="border-t border-gray-200">
                  {/* Summary Section */}
                  {hasSummary ? (
                    <div className={`p-4 border-b border-gray-200 ${isSkipped ? 'bg-red-50' : 'bg-green-50/50'}`}>
                      <div className="flex items-center gap-2 mb-2">
                        {isSkipped ? (
                          <>
                            <Ban className="w-4 h-4 text-red-600" />
                            <h4 className="text-sm font-semibold text-red-900">Skipped</h4>
                          </>
                        ) : (
                          <>
                            <Sparkles className="w-4 h-4 text-green-600" />
                            <h4 className="text-sm font-semibold text-green-900">Summary</h4>
                          </>
                        )}
                      </div>
                      <p className={`text-sm whitespace-pre-wrap ${isSkipped ? 'text-red-800' : 'text-green-800'}`}>
                        {chunk.summary}
                      </p>
                      {isSkipped && chunk.skip_reason && (
                        <p className="text-xs text-red-600 mt-2">
                          Reason: {chunk.skip_reason}
                        </p>
                      )}
                    </div>
                  ) : (
                    <div className="p-4 bg-gray-50 border-b border-gray-200">
                      <button
                        onClick={() => handleSummarize(chunk.id)}
                        disabled={summarizingId === chunk.id}
                        className="btn-primary text-sm gap-2"
                      >
                        {summarizingId === chunk.id ? (
                          <>
                            <Loader2 className="w-4 h-4 animate-spin" />
                            Generating...
                          </>
                        ) : (
                          <>
                            <Sparkles className="w-4 h-4" />
                            Generate Summary
                          </>
                        )}
                      </button>
                    </div>
                  )}

                  {/* Original Content */}
                  <div className="p-4">
                    <h4 className="text-sm font-semibold text-gray-700 mb-2 flex items-center gap-2">
                      <FileText className="w-4 h-4" />
                      Original Content
                    </h4>
                    <div className="prose prose-sm max-w-none">
                      <p className="text-gray-600 whitespace-pre-wrap">
                        {chunk.content}
                      </p>
                    </div>
                  </div>
                </div>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}

export default ChunkViewer