import { useState, useEffect } from 'react'
import { X } from 'lucide-react'

function ProgressBar({ progress, message, isComplete, onCancel, showCancel = false }) {
  return (
    <div className="w-full">
      <div className="flex justify-between mb-1 items-center">
        <span className="text-sm font-medium text-primary-700">{message}</span>
        <div className="flex items-center gap-2">
          <span className="text-sm font-medium text-primary-700">{Math.round(progress)}%</span>
          {showCancel && !isComplete && onCancel && (
            <button
              onClick={onCancel}
              className="p-1 text-gray-400 hover:text-red-500 hover:bg-red-50 rounded transition-colors"
              title="Cancel processing"
            >
              <X className="w-4 h-4" />
            </button>
          )}
        </div>
      </div>
      <div className="w-full bg-gray-200 rounded-full h-2.5">
        <div 
          className={`h-2.5 rounded-full transition-all duration-300 ${
            isComplete ? 'bg-green-600' : 'bg-primary-600'
          }`}
          style={{ width: `${progress}%` }}
        ></div>
      </div>
    </div>
  )
}

export default ProgressBar
