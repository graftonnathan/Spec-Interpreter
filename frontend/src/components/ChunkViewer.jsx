import { useState } from 'react'
import { 
  ChevronDown, 
  ChevronRight, 
  FileText,
  Sparkles,
  Ban
} from 'lucide-react'

function ChunkViewer({ chunks }) {
  const [expandedChunks, setExpandedChunks] = useState(new Set())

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
              className={`card overflow-hidden transition-colors ${
                isSkipped 
                  ? 'border-red-200 dark:border-red-700 bg-red-50/30 dark:bg-red-900/20' 
                  : hasSummary 
                    ? 'border-green-200 dark:border-green-700 bg-green-50/20 dark:bg-green-900/10'
                    : ''
              }`}
            >
              {/* Header */}
              <button
                onClick={() => toggleChunk(chunk.id)}
                className="w-full flex items-center gap-3 p-4 hover:bg-gray-50 dark:hover:bg-gray-800 transition-colors text-left"
              >
                {isExpanded ? (
                  <ChevronDown className="w-5 h-5 text-gray-400 dark:text-gray-500" />
                ) : (
                  <ChevronRight className="w-5 h-5 text-gray-400 dark:text-gray-500" />
                )}

                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-3 flex-wrap">
                    <h3 className="font-medium text-gray-900 dark:text-gray-100 truncate">
                      {chunk.title || chunk.section_title || `Section ${index + 1}`}
                    </h3>
                    {isSkipped ? (
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-red-100 dark:bg-red-900/40 text-red-700 dark:text-red-300">
                        <Ban className="w-3 h-3" />
                        Skipped
                      </span>
                    ) : hasSummary ? (
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-green-100 dark:bg-green-900/40 text-green-700 dark:text-green-300">
                        <Sparkles className="w-3 h-3" />
                        Summarized
                      </span>
                    ) : null}
                  </div>
                  <p className="text-sm text-gray-500 dark:text-gray-400 mt-0.5">
                    Pages {chunk.page_start}-{chunk.page_end} • {chunk.content.length.toLocaleString()} characters
                    {chunk.section_title && chunk.title && chunk.title !== chunk.section_title && (
                      <span className="text-xs text-gray-400 dark:text-gray-500 ml-2">Original: {chunk.section_title}</span>
                    )}
                  </p>
                </div>
              </button>

              {/* Content */}
              {isExpanded && (
                <div className="border-t border-gray-200 dark:border-gray-700">
                  {/* Summary Section - Only show if exists */}
                  {hasSummary && (
                    <div className={`p-4 border-b border-gray-200 dark:border-gray-700 ${isSkipped ? 'bg-red-50 dark:bg-red-900/20' : 'bg-green-50/50 dark:bg-green-900/20'}`}>
                      <div className="flex items-center gap-2 mb-2">
                        {isSkipped ? (
                          <>
                            <Ban className="w-4 h-4 text-red-600 dark:text-red-400" />
                            <h4 className="text-sm font-semibold text-red-900 dark:text-red-300">Skipped</h4>
                          </>
                        ) : (
                          <>
                            <Sparkles className="w-4 h-4 text-green-600 dark:text-green-400" />
                            <h4 className="text-sm font-semibold text-green-900 dark:text-green-300">Summary</h4>
                          </>
                        )}
                      </div>
                      <p className={`text-sm whitespace-pre-wrap leading-relaxed ${isSkipped ? 'text-red-800 dark:text-red-300' : 'text-green-800 dark:text-green-300'}`}>
                        {chunk.summary}
                      </p>
                      {isSkipped && chunk.skip_reason && (
                        <p className="text-xs text-red-600 dark:text-red-400 mt-2">
                          Reason: {chunk.skip_reason}
                        </p>
                      )}
                    </div>
                  )}

                  {/* Original Content */}
                  <div className="p-4">
                    <h4 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-2 flex items-center gap-2">
                      <FileText className="w-4 h-4" />
                      Original Content
                    </h4>
                    <div className="prose prose-sm max-w-none">
                      <p className="text-gray-600 dark:text-gray-400 whitespace-pre-wrap">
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