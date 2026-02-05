import { useState } from 'react'
import { Image as ImageIcon, FileText, X } from 'lucide-react'

function ImageViewer({ images }) {
  const [selectedImage, setSelectedImage] = useState(null)

  return (
    <div className="h-full overflow-y-auto p-6">
      <div className="max-w-6xl mx-auto">
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4">
          {images.map((image) => (
            <div
              key={image.id}
              onClick={() => setSelectedImage(image)}
              className="card cursor-pointer hover:shadow-md transition-shadow overflow-hidden group"
            >
              {/* Thumbnail */}
              <div className="aspect-video bg-gray-100 flex items-center justify-center relative overflow-hidden">
                <img
                  src={`/extracted_images/${image.image_path}`}
                  alt={`Page ${image.page_number}`}
                  className="w-full h-full object-cover group-hover:scale-105 transition-transform"
                  onError={(e) => {
                    e.target.style.display = 'none'
                    e.target.nextSibling.style.display = 'flex'
                  }}
                />
                <div className="absolute inset-0 flex items-center justify-center bg-gray-100 hidden">
                  <ImageIcon className="w-12 h-12 text-gray-300" />
                </div>
              </div>
              
              {/* Info */}
              <div className="p-3">
                <p className="text-sm font-medium text-gray-900">
                  Page {image.page_number}
                </p>
                <p className="text-xs text-gray-500 mt-1 truncate">
                  {image.ocr_text?.substring(0, 50) || 'No OCR text'}...
                </p>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Modal */}
      {selectedImage && (
        <div 
          className="fixed inset-0 bg-black/80 z-50 flex items-center justify-center p-4"
          onClick={() => setSelectedImage(null)}
        >
          <div 
            className="bg-white rounded-xl max-w-4xl w-full max-h-[90vh] overflow-hidden"
            onClick={(e) => e.stopPropagation()}
          >
            {/* Modal Header */}
            <div className="flex items-center justify-between p-4 border-b border-gray-200">
              <div>
                <h3 className="font-semibold text-gray-900">
                  Image from Page {selectedImage.page_number}
                </h3>
                <p className="text-sm text-gray-500">
                  {selectedImage.image_path.split('/').pop()}
                </p>
              </div>
              <button
                onClick={() => setSelectedImage(null)}
                className="p-2 text-gray-400 hover:text-gray-600 hover:bg-gray-100 rounded-lg"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {/* Modal Content */}
            <div className="p-4 overflow-y-auto max-h-[calc(90vh-200px)]">
              <div className="flex flex-col gap-4">
                {/* Image */}
                <div className="bg-gray-100 rounded-lg p-4 flex items-center justify-center">
                  <img
                    src={`/extracted_images/${selectedImage.image_path}`}
                    alt={`Page ${selectedImage.page_number}`}
                    className="max-w-full max-h-[50vh] object-contain rounded-lg shadow-sm"
                    onError={(e) => {
                      e.target.style.display = 'none'
                      e.target.nextSibling.style.display = 'flex'
                    }}
                  />
                  <div className="text-center py-12 hidden">
                    <ImageIcon className="w-16 h-16 text-gray-300 mx-auto mb-2" />
                    <p className="text-gray-500">Preview not available for this format</p>
                  </div>
                </div>

                {/* OCR Text */}
                {selectedImage.ocr_text && (
                  <div className="bg-gray-50 rounded-lg p-4">
                    <h4 className="text-sm font-semibold text-gray-700 mb-2 flex items-center gap-2">
                      <FileText className="w-4 h-4" />
                      OCR Text
                    </h4>
                    <pre className="text-sm text-gray-600 whitespace-pre-wrap font-mono">
                      {selectedImage.ocr_text}
                    </pre>
                  </div>
                )}

                {/* AI Description */}
                {selectedImage.description && (
                  <div className="bg-primary-50 rounded-lg p-4">
                    <h4 className="text-sm font-semibold text-primary-900 mb-2">
                      AI Description
                    </h4>
                    <p className="text-sm text-primary-800">
                      {selectedImage.description}
                    </p>
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

export default ImageViewer