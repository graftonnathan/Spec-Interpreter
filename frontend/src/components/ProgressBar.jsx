import { useState, useEffect } from 'react'

function ProgressBar({ progress, message, isComplete }) {
  return (
    <div className="w-full">
      <div className="flex justify-between mb-1">
        <span className="text-sm font-medium text-primary-700">{message}</span>
        <span className="text-sm font-medium text-primary-700">{Math.round(progress)}%</span>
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
