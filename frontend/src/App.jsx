import { useState } from 'react'
import { Routes, Route } from 'react-router-dom'
import { JobProvider } from './contexts/JobContext'
import Sidebar from './components/Sidebar'
import JobProgressBar from './components/JobProgressBar'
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
    <JobProvider>
      <div className="flex h-screen bg-gray-50">
        <Sidebar onUploadClick={() => setShowUpload(true)} refreshTrigger={refreshDocs} />
        
        <main className="flex-1 overflow-hidden flex flex-col">
          {/* Global Job Progress Bar */}
          <JobProgressBar />
          
          <div className="flex-1 overflow-hidden">
            <Routes>
              <Route path="/" element={<div className="flex items-center justify-center h-full text-gray-500">
                <div className="text-center">
                  <h2 className="text-2xl font-semibold mb-2">Welcome to Spec Interpreter</h2>
                  <p>Select a document from the sidebar or upload a new PDF</p>
                </div>
              </div>} />
              <Route path="/document/:id" element={<DocumentViewer />} />
              <Route path="/settings" element={<Settings />} />
            </Routes>
          </div>
        </main>

        {showUpload && (
          <UploadModal 
            onClose={() => setShowUpload(false)} 
            onSuccess={handleUploadSuccess}
          />
        )}
      </div>
    </JobProvider>
  )
}

export default App
