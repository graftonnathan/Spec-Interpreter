import { useEffect, useState, useRef } from 'react'
import { 
  Save, 
  CheckCircle, 
  AlertCircle, 
  Loader2,
  Server,
  FileText,
  Scissors,
  TestTube,
  RefreshCw,
  Settings2,
  Plus,
  Trash2,
  X,
  Filter,
  Target,
  Info
} from 'lucide-react'
import ModelSelector from '../components/Settings/ModelSelector'

function Settings() {
  const [settings, setSettings] = useState(null)
  const [presets, setPresets] = useState({})
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [testing, setTesting] = useState(false)
  const [message, setMessage] = useState(null)
  const [activeTab, setActiveTab] = useState(() => {
    // Load from localStorage on initial render
    return localStorage.getItem('settings_activeTab') || 'api'
  })
  const [availableModels, setAvailableModels] = useState([])
  const [fetchingModels, setFetchingModels] = useState(false)
  
  // Profile management state
  const [profiles, setProfiles] = useState([])
  const [editingProfile, setEditingProfile] = useState(null)
  const [showProfileForm, setShowProfileForm] = useState(false)
  const [showDeleteConfirm, setShowDeleteConfirm] = useState(false)
  const [profileToDelete, setProfileToDelete] = useState(null)
  const profileFormRef = useRef(null)
  const [profileForm, setProfileForm] = useState({
    name: '',
    description: '',
    emphasize_keywords: '',
    omit_keywords: '',
    context_clues: '',
    filter_images: 1,
    filter_chunks: 1,
    prompt_template: ''
  })

  useEffect(() => {
    fetchSettings()
    fetchPresets()
    fetchProfiles()
  }, [])

  // Save activeTab to localStorage when it changes
  useEffect(() => {
    localStorage.setItem('settings_activeTab', activeTab)
  }, [activeTab])

  // Profile form now expands in place without scrolling

  // Auto-fetch models when URL or key changes (debounced)
  useEffect(() => {
    if (!settings?.api_url) return
    
    const timeout = setTimeout(() => {
      fetchModels()
    }, 1000)
    
    return () => clearTimeout(timeout)
  }, [settings?.api_url, settings?.api_key])

  const fetchSettings = async () => {
    try {
      const response = await fetch('/api/settings')
      const data = await response.json()
      setSettings(data)
    } catch (error) {
      console.error('Failed to fetch settings:', error)
    } finally {
      setLoading(false)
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

  const saveProfile = async () => {
    try {
      const url = editingProfile 
        ? `/api/profiles/${editingProfile.id}` 
        : '/api/profiles'
      const method = editingProfile ? 'PUT' : 'POST'
      
      const response = await fetch(url, {
        method,
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(profileForm)
      })
      
      if (response.ok) {
        await fetchProfiles()
        setShowProfileForm(false)
        setEditingProfile(null)
        setProfileForm({
          name: '',
          description: '',
          emphasize_keywords: '',
          omit_keywords: '',
          context_clues: '',
          filter_images: 1,
          filter_chunks: 1
        })
        setMessage({ type: 'success', text: `Profile ${editingProfile ? 'updated' : 'created'} successfully!` })
      } else {
        throw new Error('Failed to save profile')
      }
    } catch (error) {
      setMessage({ type: 'error', text: 'Failed to save profile' })
    }
  }

  const confirmDeleteProfile = (profileId) => {
    setProfileToDelete(profileId)
    setShowDeleteConfirm(true)
  }

  const cancelDeleteProfile = () => {
    setProfileToDelete(null)
    setShowDeleteConfirm(false)
  }

  const deleteProfile = async () => {
    if (!profileToDelete) return

    try {
      const response = await fetch(`/api/profiles/${profileToDelete}`, {
        method: 'DELETE'
      })

      if (response.ok) {
        await fetchProfiles()
        setMessage({ type: 'success', text: 'Profile deleted successfully!' })
      } else {
        throw new Error('Failed to delete profile')
      }
    } catch (error) {
      setMessage({ type: 'error', text: 'Failed to delete profile' })
    } finally {
      setProfileToDelete(null)
      setShowDeleteConfirm(false)
    }
  }

  const editProfile = (profile) => {
    // Store current scroll position to restore after form expansion
    const scrollContainer = document.querySelector('.h-full.overflow-y-auto')
    const scrollTop = scrollContainer?.scrollTop || 0
    
    setEditingProfile(profile)
    setProfileForm({
      name: profile.name,
      description: profile.description || '',
      emphasize_keywords: profile.emphasize_keywords || '',
      omit_keywords: profile.omit_keywords || '',
      context_clues: profile.context_clues || '',
      filter_images: profile.filter_images,
      filter_chunks: profile.filter_chunks,
      prompt_template: profile.prompt_template || ''
    })
    setShowProfileForm(true)
    
    // Restore scroll position after form renders
    setTimeout(() => {
      if (scrollContainer) {
        scrollContainer.scrollTop = scrollTop
      }
    }, 0)
  }

  const newProfile = () => {
    // Store current scroll position to restore after form expansion
    const scrollContainer = document.querySelector('.h-full.overflow-y-auto')
    const scrollTop = scrollContainer?.scrollTop || 0
    
    setEditingProfile(null)
    setProfileForm({
      name: '',
      description: '',
      emphasize_keywords: '',
      omit_keywords: '',
      context_clues: '',
      filter_images: 1,
      filter_chunks: 1,
      prompt_template: ''
    })
    setShowProfileForm(true)
    
    // Restore scroll position after form renders
    setTimeout(() => {
      if (scrollContainer) {
        scrollContainer.scrollTop = scrollTop
      }
    }, 0)
  }

  const fetchModels = async () => {
    if (!settings?.api_url) return
    
    setFetchingModels(true)
    try {
      const params = new URLSearchParams({
        url: settings.api_url,
        key: settings.api_key || ''
      })
      const response = await fetch(`/api/models?${params}`)
      const data = await response.json()
      
      if (data.success) {
        setAvailableModels(data.models)
      } else {
        setAvailableModels([])
        setMessage({ type: 'error', text: `Failed to fetch models: ${data.error}` })
      }
    } catch (error) {
      console.error('Failed to fetch models:', error)
      setAvailableModels([])
      setMessage({ type: 'error', text: 'Failed to fetch models' })
    } finally {
      setFetchingModels(false)
    }
  }

  const fetchPresets = async () => {
    try {
      const response = await fetch('/api/presets')
      const data = await response.json()
      setPresets(data)
    } catch (error) {
      console.error('Failed to fetch presets:', error)
    }
  }

  const handleSave = async () => {
    setSaving(true)
    setMessage(null)
    try {
      const response = await fetch('/api/settings', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(settings)
      })
      if (response.ok) {
        setMessage({ type: 'success', text: 'Settings saved successfully!' })
      } else {
        throw new Error('Failed to save')
      }
    } catch (error) {
      setMessage({ type: 'error', text: 'Failed to save settings' })
    } finally {
      setSaving(false)
    }
  }

  const handleTestConnection = async () => {
    setTesting(true)
    setMessage(null)
    try {
      // Pass current form values so test uses unsaved settings
      const params = new URLSearchParams({
        url: settings.api_url || '',
        key: settings.api_key || ''
      })
      const response = await fetch(`/api/settings/test-api?${params}`, {
        method: 'POST'
      })
      const data = await response.json()
      if (data.success) {
        setMessage({ type: 'success', text: `Connection successful! Response: "${data.response}"` })
      } else {
        setMessage({ type: 'error', text: `Connection failed: ${data.error}` })
      }
    } catch (error) {
      setMessage({ type: 'error', text: 'Connection test failed' })
    } finally {
      setTesting(false)
    }
  }

  const handlePresetChange = (presetKey) => {
    const preset = presets[presetKey]
    if (preset) {
      setSettings(prev => ({
        ...prev,
        api_preset: presetKey,
        api_url: preset.url,
        api_model: preset.model,
        max_context_tokens: preset.context_tokens || 4096
      }))
    } else {
      setSettings(prev => ({ ...prev, api_preset: presetKey }))
    }
  }

  const updateSetting = (key, value) => {
    setSettings(prev => ({ ...prev, [key]: value }))
  }

  if (loading || !settings) {
    return (
      <div className="flex items-center justify-center h-full">
        <Loader2 className="w-8 h-8 animate-spin text-primary-600" />
      </div>
    )
  }

  const tabs = [
    { id: 'api', label: 'API Setup', icon: Server },
    { id: 'parsing', label: 'Parsing', icon: FileText },
    { id: 'chunking', label: 'Chunking', icon: Scissors },
    { id: 'profiles', label: 'Profiles', icon: Settings2 },
  ]

  return (
    <div className="h-full overflow-y-auto">
      <div className="max-w-4xl mx-auto p-6">
        {/* Header */}
        <div className="flex items-center justify-between mb-6">
          <div>
            <h1 className="text-2xl font-bold text-gray-900">Settings</h1>
            <p className="text-gray-500">Configure your document processing preferences</p>
          </div>
          {activeTab !== 'profiles' && (
            <button
              onClick={handleSave}
              disabled={saving}
              className="btn-primary gap-2"
            >
              {saving ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  Saving...
                </>
              ) : (
                <>
                  <Save className="w-4 h-4" />
                  Save Changes
                </>
              )}
            </button>
          )}
        </div>

        {/* Message */}
        {message && (
          <div className={`mb-6 p-4 rounded-lg flex items-center gap-3 message-box ${
            message.type === 'success' 
              ? 'bg-green-50 dark:bg-green-900/20 text-green-700 dark:text-green-300 border border-green-200 dark:border-green-700 success' 
              : 'bg-red-50 dark:bg-red-900/20 text-red-700 dark:text-red-300 border border-red-200 dark:border-red-700 error'
          }`}>
            {message.type === 'success' ? (
              <CheckCircle className="w-5 h-5" />
            ) : (
              <AlertCircle className="w-5 h-5" />
            )}
            {message.text}
          </div>
        )}

        {/* Tabs */}
        <div className="card mb-6">
          <div className="border-b border-gray-200">
            <div className="flex flex-wrap">
              {tabs.map(tab => (
                <button
                  key={tab.id}
                  onClick={() => setActiveTab(tab.id)}
                  className={`flex items-center gap-2 px-6 py-4 text-sm font-medium border-b-2 transition-all duration-200 ${
                    activeTab === tab.id
                      ? 'border-primary-600 text-primary-600'
                      : 'border-transparent text-gray-500 hover:text-gray-600 hover:border-gray-300 dark:hover:text-gray-400 dark:hover:border-gray-600'
                  }`}
                >
                  <tab.icon className="w-4 h-4" />
                  {tab.label}
                </button>
              ))}
            </div>
          </div>

          <div className="p-6">
            {/* API Setup Tab */}
            {activeTab === 'api' && (
              <div className="space-y-6">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-2">
                    API Provider
                  </label>
                  <select
                    value={settings.api_preset}
                    onChange={(e) => handlePresetChange(e.target.value)}
                    className="input"
                  >
                    {Object.keys(presets).map(key => (
                      <option key={key} value={key}>
                        {key.charAt(0).toUpperCase() + key.slice(1)}
                      </option>
                    ))}
                    <option value="custom">Custom</option>
                  </select>
                </div>

                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-2">
                    API URL
                  </label>
                  <input
                    type="text"
                    value={settings.api_url}
                    onChange={(e) => updateSetting('api_url', e.target.value)}
                    className="input"
                    placeholder="https://api.example.com/v1"
                  />
                </div>

                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-2">
                    API Key
                  </label>
                  <input
                    type="password"
                    value={settings.api_key}
                    onChange={(e) => updateSetting('api_key', e.target.value)}
                    className="input"
                    placeholder="sk-..."
                  />
                </div>

                <div>
                  <div className="flex items-center justify-between mb-2">
                    <label className="block text-sm font-medium text-gray-700">
                      Model
                    </label>
                    <button
                      onClick={fetchModels}
                      disabled={fetchingModels || !settings.api_url}
                      className="text-xs flex items-center gap-1 text-primary-600 hover:text-primary-700 disabled:text-gray-400"
                    >
                      <RefreshCw className={`w-3 h-3 ${fetchingModels ? 'animate-spin' : ''}`} />
                      {fetchingModels ? 'Loading...' : 'Refresh list'}
                    </button>
                  </div>
                  <ModelSelector
                    value={settings.api_model || ''}
                    onChange={(value) => updateSetting('api_model', value)}
                    disabled={false}
                    placeholder="Enter model name or select from list..."
                    availableModels={availableModels}
                  />
                </div>

                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-2">
                    Context Window (tokens)
                  </label>
                  <select
                    value={settings.max_context_tokens}
                    onChange={(e) => updateSetting('max_context_tokens', parseInt(e.target.value))}
                    className="input"
                  >
                    <option value={4096}>4K (GPT-3.5, small models)</option>
                    <option value={8192}>8K (GPT-4, Claude 3 Haiku)</option>
                    <option value={32768}>32K (GPT-4-32k, Claude 3 Sonnet)</option>
                    <option value={128000}>128K (Claude 3 Opus, GPT-4 Turbo)</option>
                    <option value={200000}>200K (Claude 3.5 Sonnet)</option>
                    <option value={256000}>256K (Kimi K2.5)</option>
                  </select>
                  <p className="text-sm text-gray-500 mt-1">
                    Maximum context window size for the selected model. Content will be truncated if it exceeds this limit.
                  </p>
                </div>

                <div className="pt-4 border-t border-gray-200">
                  <button
                    onClick={handleTestConnection}
                    disabled={testing}
                    className="btn-secondary gap-2"
                  >
                    {testing ? (
                      <>
                        <Loader2 className="w-4 h-4 animate-spin" />
                        Testing...
                      </>
                    ) : (
                      <>
                        <TestTube className="w-4 h-4" />
                        Test Connection
                      </>
                    )}
                  </button>
                </div>
              </div>
            )}

            {/* Parsing Tab */}
            {activeTab === 'parsing' && (
              <div className="space-y-6">
                <div className="flex items-center justify-between">
                  <div>
                    <label className="block text-sm font-medium text-gray-700">
                      Extract Images
                    </label>
                    <p className="text-sm text-gray-500">
                      Extract embedded images from PDFs for analysis
                    </p>
                  </div>
                  <input
                    type="checkbox"
                    checked={settings.extract_images === 1}
                    onChange={(e) => updateSetting('extract_images', e.target.checked ? 1 : 0)}
                    className="w-5 h-5 text-primary-600 rounded focus:ring-primary-500"
                  />
                </div>

                <div className="flex items-center justify-between">
                  <div>
                    <label className="block text-sm font-medium text-gray-700">
                      Enable OCR
                    </label>
                    <p className="text-sm text-gray-500">
                      Run OCR on extracted images to detect text and diagrams
                    </p>
                  </div>
                  <input
                    type="checkbox"
                    checked={settings.ocr_enabled === 1}
                    onChange={(e) => updateSetting('ocr_enabled', e.target.checked ? 1 : 0)}
                    className="w-5 h-5 text-primary-600 rounded focus:ring-primary-500"
                  />
                </div>

                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-2">
                    OCR Language
                  </label>
                  <select
                    value={settings.ocr_language}
                    onChange={(e) => updateSetting('ocr_language', e.target.value)}
                    className="input"
                  >
                    <option value="eng">English</option>
                    <option value="eng+deu">English + German</option>
                    <option value="eng+fra">English + French</option>
                    <option value="eng+spa">English + Spanish</option>
                  </select>
                </div>
              </div>
            )}

            {/* Chunking Tab */}
            {activeTab === 'chunking' && (
              <div className="space-y-6">
                <div className="bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-700 rounded-lg p-4 mb-4 message-box info">
                  <div className="flex items-start gap-3">
                    <AlertCircle className="w-5 h-5 text-blue-600 dark:text-blue-400 mt-0.5" />
                    <div className="text-sm text-blue-800 dark:text-blue-300">
                      <strong className="text-blue-900 dark:text-blue-200">Token-Based Chunking</strong>
                      <p className="mt-1 text-blue-700 dark:text-blue-400">
                        Chunk sizes are now measured in tokens, not characters. This ensures chunks fit within the AI's context window.
                        Large sections will be automatically split if they exceed the token limit.
                      </p>
                    </div>
                  </div>
                </div>

                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-2">
                    Chunking Strategy
                  </label>
                  <select
                    value={settings.chunking_strategy}
                    onChange={(e) => updateSetting('chunking_strategy', e.target.value)}
                    className="input"
                  >
                    <option value="headers">By Section Headers (Recommended)</option>
                    <option value="pages">By Page Groups</option>
                    <option value="fixed">Fixed Size</option>
                  </select>
                </div>

                {settings.chunking_strategy === 'headers' && (
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-2">
                      Header Font Size Threshold (points)
                    </label>
                    <input
                      type="number"
                      value={settings.header_font_size_threshold}
                      onChange={(e) => updateSetting('header_font_size_threshold', parseInt(e.target.value))}
                      className="input"
                      min="8"
                      max="72"
                    />
                    <p className="text-sm text-gray-500 mt-1">
                      Text with font size ≥ this value is treated as a section header
                    </p>
                  </div>
                )}

                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-2">
                    Maximum Chunk Size (tokens)
                  </label>
                  <select
                    value={settings.max_chunk_size}
                    onChange={(e) => updateSetting('max_chunk_size', parseInt(e.target.value))}
                    className="input"
                  >
                    <option value={2000}>2K tokens (~1500 words)</option>
                    <option value={4000}>4K tokens (~3000 words)</option>
                    <option value={8000}>8K tokens (~6000 words)</option>
                    <option value={16000}>16K tokens (~12000 words)</option>
                    <option value={32000}>32K tokens (~24000 words)</option>
                  </select>
                  <p className="text-sm text-gray-500 mt-1">
                    Maximum tokens per chunk. Sections exceeding this will be auto-split. Ensure this is smaller than your model's context window.
                  </p>
                </div>
              </div>
            )}

            {/* Profiles Tab */}
            {activeTab === 'profiles' && (
              <div className="space-y-6">
                <div className="flex items-center justify-between">
                  <div>
                    <h3 className="text-lg font-medium text-gray-900">Processing Profiles</h3>
                    <p className="text-sm text-gray-500">
                      Create profiles to filter and emphasize content based on keywords
                    </p>
                  </div>
                  <button
                    onClick={newProfile}
                    className="btn-primary gap-2"
                  >
                    <Plus className="w-4 h-4" />
                    New Profile
                  </button>
                </div>

                {/* Profile Form */}
                {showProfileForm && (
                  <div ref={profileFormRef} className="bg-white dark:bg-gray-800 rounded-lg border border-gray-200 dark:border-gray-700 shadow-sm overflow-hidden">
                    <div className="bg-gray-50 px-6 py-4 border-b border-gray-200 flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <Settings2 className="w-5 h-5 text-primary-600" />
                        <h4 className="font-medium text-gray-900">
                          {editingProfile ? 'Edit Profile' : 'New Profile'}
                        </h4>
                      </div>
                      <button
                        onClick={() => setShowProfileForm(false)}
                        className="text-gray-400 hover:text-gray-600 p-1 hover:bg-gray-200 rounded"
                      >
                        <X className="w-5 h-5" />
                      </button>
                    </div>

                    <div className="p-6 space-y-6">
                      {/* Basic Info Section */}
                      <div className="bg-gray-50 rounded-lg p-4">
                        <h5 className="text-sm font-semibold text-gray-700 mb-3 flex items-center gap-3">
                          <span className="w-7 h-7 rounded-full bg-primary-100 dark:bg-primary-900/40 text-primary-600 dark:text-primary-400 flex items-center justify-center text-xs font-semibold">1</span>
                          Basic Information
                        </h5>
                        <div className="space-y-4">
                          <div>
                            <label className="block text-sm font-medium text-gray-700 mb-1">
                              Profile Name <span className="text-red-500">*</span>
                            </label>
                            <input
                              type="text"
                              value={profileForm.name}
                              onChange={(e) => setProfileForm({...profileForm, name: e.target.value})}
                              className="input"
                              placeholder="e.g., Electrical Engineering Focus"
                            />
                          </div>

                          <div>
                            <label className="block text-sm font-medium text-gray-700 mb-1">
                              Description
                            </label>
                            <input
                              type="text"
                              value={profileForm.description}
                              onChange={(e) => setProfileForm({...profileForm, description: e.target.value})}
                              className="input"
                              placeholder="Brief description of this profile's purpose"
                            />
                          </div>
                        </div>
                      </div>

                      {/* Keyword Filters Section */}
                      <div className="bg-gray-50 rounded-lg p-4">
                        <h5 className="text-sm font-semibold text-gray-700 mb-3 flex items-center gap-3">
                          <span className="w-7 h-7 rounded-full bg-primary-100 dark:bg-primary-900/40 text-primary-600 dark:text-primary-400 flex items-center justify-center text-xs font-semibold">2</span>
                          Keyword Filters
                        </h5>
                        
                        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                          {/* Emphasize Keywords */}
                          <div className="bg-green-50 dark:bg-green-900/20 rounded-lg p-4 border border-green-100 dark:border-green-800">
                            <label className="block text-sm font-semibold text-green-800 dark:text-green-300 mb-2 flex items-center gap-2">
                              <Target className="w-4 h-4" />
                              Emphasize Keywords
                            </label>
                            <textarea
                              value={profileForm.emphasize_keywords}
                              onChange={(e) => setProfileForm({...profileForm, emphasize_keywords: e.target.value})}
                              className="input border-green-200 dark:border-green-700 focus:border-green-500 focus:ring-green-500"
                              rows={4}
                              placeholder="voltage, current, power, efficiency&#10;thermal management&#10;signal integrity"
                            />
                            <div className="mt-2 text-xs text-green-700 dark:text-green-300 bg-green-100 dark:bg-green-900/40 rounded p-2">
                              <strong>What this does:</strong> Keywords that will be prepended to the section title to guide AI focus. Helps the AI prioritize specific topics.
                            </div>
                          </div>

                          {/* Omit Keywords */}
                          <div className="bg-red-50 dark:bg-red-900/20 rounded-lg p-4 border border-red-100 dark:border-red-800">
                            <label className="block text-sm font-semibold text-red-800 dark:text-red-300 mb-2 flex items-center gap-2">
                              <Filter className="w-4 h-4" />
                              Omit Keywords
                            </label>
                            <textarea
                              value={profileForm.omit_keywords}
                              onChange={(e) => setProfileForm({...profileForm, omit_keywords: e.target.value})}
                              className="input border-red-200 dark:border-red-700 focus:border-red-500 focus:ring-red-500"
                              rows={4}
                              placeholder="mechanical, plumbing&#10;legal disclaimer&#10;warranty terms, revision history"
                            />
                            <div className="mt-2 text-xs text-red-700 dark:text-red-300 bg-red-100 dark:bg-red-900/40 rounded p-2">
                              <strong>What this does:</strong> Sections and images containing these keywords will be completely skipped during processing.
                            </div>
                          </div>
                        </div>

                        {/* Filter Options */}
                        <div className="mt-4 flex flex-wrap gap-6">
                          <label className="flex items-center gap-2 bg-white dark:bg-gray-800 px-3 py-2 rounded-lg border border-gray-200 dark:border-gray-600">
                            <input
                              type="checkbox"
                              checked={profileForm.filter_chunks === 1}
                              onChange={(e) => setProfileForm({...profileForm, filter_chunks: e.target.checked ? 1 : 0})}
                              className="w-4 h-4 text-primary-600 rounded"
                            />
                            <span className="text-sm text-gray-700 dark:text-gray-300">Filter text chunks</span>
                          </label>
                          <label className="flex items-center gap-2 bg-white dark:bg-gray-800 px-3 py-2 rounded-lg border border-gray-200 dark:border-gray-600">
                            <input
                              type="checkbox"
                              checked={profileForm.filter_images === 1}
                              onChange={(e) => setProfileForm({...profileForm, filter_images: e.target.checked ? 1 : 0})}
                              className="w-4 h-4 text-primary-600 rounded"
                            />
                            <span className="text-sm text-gray-700 dark:text-gray-300">Filter images by OCR text</span>
                          </label>
                        </div>
                      </div>

                      {/* Context & Prompt Section */}
                      <div className="bg-gray-50 rounded-lg p-4">
                        <h5 className="text-sm font-semibold text-gray-700 mb-3 flex items-center gap-3">
                          <span className="w-7 h-7 rounded-full bg-primary-100 dark:bg-primary-900/40 text-primary-600 dark:text-primary-400 flex items-center justify-center text-xs font-semibold">3</span>
                          Context & Prompting
                        </h5>
                        
                        <div className="space-y-4">
                          <div className="bg-blue-50 dark:bg-blue-900/20 rounded-lg p-4 border border-blue-100 dark:border-blue-800">
                            <label className="block text-sm font-semibold text-blue-800 dark:text-blue-300 mb-2">
                              Context Clues
                            </label>
                            <textarea
                              value={profileForm.context_clues}
                              onChange={(e) => setProfileForm({...profileForm, context_clues: e.target.value})}
                              rows={3}
                              className="input border-blue-200 dark:border-blue-700 focus:border-blue-500 focus:ring-blue-500"
                              placeholder="This document is about a high-voltage power supply for industrial applications..."
                            />
                            <div className="mt-2 text-xs text-blue-700 dark:text-blue-300 bg-blue-100 dark:bg-blue-900/40 rounded p-2">
                              <strong>What this does:</strong> Additional background info inserted at the start of the prompt. Helps the AI understand the broader context of the document.
                            </div>
                          </div>

                          <div className="bg-purple-50 dark:bg-purple-900/20 rounded-lg p-4 border border-purple-100 dark:border-purple-800">
                            <label className="block text-sm font-semibold text-purple-800 dark:text-purple-300 mb-2">
                              Custom Prompt Template
                            </label>
                            <textarea
                              value={profileForm.prompt_template}
                              onChange={(e) => setProfileForm({...profileForm, prompt_template: e.target.value})}
                              className="input font-mono text-sm border-purple-200 dark:border-purple-700 focus:border-purple-500 focus:ring-purple-500"
                              rows={8}
                              placeholder={"Summarize the following section:\\n\\nSection: {section_title}\\n\\nContent:\\n{content}\\n\\nProvide a concise summary:"}
                            />
                            <div className="mt-2 text-xs text-purple-700 dark:text-purple-300 bg-purple-100 dark:bg-purple-900/40 rounded p-2">
                              <strong>What this does:</strong> The full prompt template sent to the AI. Use {'{content}'} and {'{section_title}'} as placeholders. Uses global setting if left empty.
                            </div>
                          </div>
                        </div>
                      </div>

                      {/* Action Buttons */}
                      <div className="flex justify-end gap-3 pt-4 border-t border-gray-200">
                        <button
                          onClick={() => setShowProfileForm(false)}
                          className="btn-secondary"
                        >
                          Cancel
                        </button>
                        <button
                          onClick={saveProfile}
                          disabled={!profileForm.name.trim()}
                          className="btn-primary"
                        >
                          {editingProfile ? 'Update Profile' : 'Create Profile'}
                        </button>
                      </div>
                    </div>
                  </div>
                )}

                {/* Profiles List */}
                <div className="space-y-3">
                  {profiles.length === 0 ? (
                    <div className="text-center py-8 bg-gray-50 dark:bg-gray-800/50 rounded-lg">
                      <Settings2 className="w-10 h-10 text-gray-200 dark:text-gray-600 mx-auto mb-3" />
                      <p className="text-sm text-gray-500 dark:text-gray-400">No profiles yet</p>
                      <p className="text-xs text-gray-400 dark:text-gray-500 mt-1 mb-4">Create a profile to filter document content</p>
                      <button
                        onClick={newProfile}
                        className="btn-primary btn-sm gap-1.5"
                      >
                        <Plus className="w-3.5 h-3.5" />
                        Create Profile
                      </button>
                    </div>
                  ) : (
                    profiles.map(profile => (
                      <div
                        key={profile.id}
                        className="flex items-start justify-between p-4 bg-gray-50 rounded-lg hover:bg-gray-100 transition-colors"
                      >
                        <div className="flex-1">
                          <div className="flex items-center gap-2">
                            <h4 className="font-medium text-gray-900">{profile.name}</h4>
                            <span className="text-xs text-gray-400">
                              Created {new Date(profile.created_at).toLocaleDateString()}
                            </span>
                          </div>
                          {profile.description && (
                            <p className="text-sm text-gray-500 mt-1">{profile.description}</p>
                          )}
                          <div className="flex flex-wrap gap-2 mt-2">
                            {profile.emphasize_keywords && (
                              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs bg-green-100 dark:bg-green-900/40 text-green-700 dark:text-green-300">
                                <Target className="w-3 h-3" />
                                {profile.emphasize_keywords}
                              </span>
                            )}
                            {profile.omit_keywords && (
                              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs bg-red-100 dark:bg-red-900/40 text-red-700 dark:text-red-300">
                                <Filter className="w-3 h-3" />
                                {profile.omit_keywords}
                              </span>
                            )}
                            {profile.filter_chunks === 1 && (
                              <span className="text-xs text-gray-500 dark:text-gray-400">• Filters chunks</span>
                            )}
                            {profile.filter_images === 1 && (
                              <span className="text-xs text-gray-500 dark:text-gray-400">• Filters images</span>
                            )}
                          </div>
                        </div>
                        <div className="flex items-center gap-2 ml-4">
                          <button
                            onClick={() => editProfile(profile)}
                            className="p-2 text-gray-400 hover:text-primary-600 hover:bg-primary-50 rounded-lg transition-colors"
                            title="Edit profile"
                          >
                            <Settings2 className="w-4 h-4" />
                          </button>
                          <button
                            onClick={() => confirmDeleteProfile(profile.id)}
                            className="p-2 text-gray-400 hover:text-red-600 hover:bg-red-50 rounded-lg transition-colors"
                            title="Delete profile"
                          >
                            <Trash2 className="w-4 h-4" />
                          </button>
                        </div>
                      </div>
                    ))
                  )}
                </div>

                {/* Delete Confirmation Dialog */}
                {showDeleteConfirm && (
                  <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
                    <div className="bg-white dark:bg-gray-800 rounded-lg shadow-xl max-w-md w-full mx-4 overflow-hidden">
                      <div className="bg-red-50 dark:bg-red-900/20 px-6 py-4 border-b border-red-200 dark:border-red-800">
                        <div className="flex items-center gap-3">
                          <div className="w-10 h-10 rounded-full bg-red-100 dark:bg-red-900/40 flex items-center justify-center">
                            <Trash2 className="w-5 h-5 text-red-600 dark:text-red-400" />
                          </div>
                          <div>
                            <h3 className="text-lg font-semibold text-red-900 dark:text-red-100">Delete Profile?</h3>
                            <p className="text-sm text-red-700 dark:text-red-300">This action cannot be undone.</p>
                          </div>
                        </div>
                      </div>

                      <div className="p-6">
                        <p className="text-gray-700 dark:text-gray-300 mb-6">
                          Are you sure you want to delete this profile? All associated settings and filters will be permanently removed.
                        </p>

                        <div className="flex justify-end gap-3">
                          <button
                            onClick={cancelDeleteProfile}
                            className="px-4 py-2 text-gray-600 dark:text-gray-400 hover:text-gray-800 dark:hover:text-gray-200 hover:bg-gray-100 dark:hover:bg-gray-700 rounded-lg transition-colors"
                          >
                            Cancel
                          </button>
                          <button
                            onClick={deleteProfile}
                            className="px-4 py-2 bg-red-600 hover:bg-red-700 text-white rounded-lg transition-colors flex items-center gap-2 shadow-sm"
                          >
                            <Trash2 className="w-4 h-4" />
                            Delete Profile
                          </button>
                        </div>
                      </div>
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}

export default Settings
