import { useState } from 'react'
import { Routes, Route } from 'react-router-dom'
import { JobProvider } from './contexts/JobContext'
import { ThemeProvider } from './contexts/ThemeContext'
import Sidebar from './components/Sidebar'
import JobProgressBar from './components/JobProgressBar'
import ThemeToggle from './components/ThemeToggle'
import DocumentViewer from './pages/DocumentViewer'
import Settings from './pages/Settings'
import UploadModal from './components/UploadModal'

function App() {
  const [showUpload, setShowUpload] = useState(false)
  const [refreshDocs, setRefreshDocs] = useState(0)

  const handleUploadSuccess = () => {
    setShowUpload(false)
    setRefreshDocs(prev => prev + 1)
  }

  return (
    <ThemeProvider>
      <JobProvider>
        <div className="flex h-screen bg-gray-50">
          <Sidebar onUploadClick={() => setShowUpload(true)} refreshTrigger={refreshDocs} />
          
          <main className="flex-1 overflow-hidden flex flex-col">
            <JobProgressBar />
            
            <div className="flex-1 overflow-hidden">
              <Routes>
                <Route path="/" element={<div className="flex items-center justify-center h-full bg-gradient-to-br from-gray-50 to-gray-100 dark:from-gray-900 dark:to-gray-800">
                  <div className="text-center max-w-md mx-auto px-6">
                    <div className="mb-6">
                      <div className="w-20 h-20 mx-auto bg-primary-100 dark:bg-primary-900/30 rounded-2xl flex items-center justify-center mb-4 shadow-lg">
                        <svg className="w-10 h-10 text-primary-600 dark:text-primary-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                        </svg>
                      </div>
                      <h2 className="text-3xl font-bold text-gray-900 dark:text-white mb-3">Welcome to Spec Interpreter</h2>
                      <p className="text-gray-600 dark:text-gray-400 text-lg leading-relaxed">
                        Upload PDF technical specifications and let AI extract key insights, obligations, and requirements.
                      </p>
                    </div>
                    <button
                      onClick={() => setShowUpload(true)}
                      className="btn-primary gap-2 text-lg px-8 py-3 shadow-lg hover:shadow-xl transition-shadow"
                    >
                      <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12" />
                      </svg>
                      Upload Your First PDF
                    </button>
                    <p className="mt-4 text-sm text-gray-500 dark:text-gray-500">
                      Or select a document from the sidebar
                    </p>
                  </div>
                </div>} />
                <Route path="/document/:id" element={<DocumentViewer />} />
                <Route path="/settings" element={<Settings />} />
              </Routes>
            </div>
          </main>

          <div className="fixed bottom-4 right-4 z-50">
            <ThemeToggle />
          </div>

          {showUpload && (
            <UploadModal 
              onClose={() => setShowUpload(false)} 
              onSuccess={handleUploadSuccess}
            />
          )}
        </div>
      </JobProvider>
    </ThemeProvider>
  )
}

export default App
