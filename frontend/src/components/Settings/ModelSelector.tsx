import { ChevronDown } from 'lucide-react';
import { MODEL_PRESETS, MODEL_PRESETS_BY_PROVIDER } from '../../config/modelPresets';

interface ModelSelectorProps {
  value: string;
  onChange: (value: string) => void;
  disabled?: boolean;
  placeholder?: string;
  availableModels?: string[];
}

export function ModelSelector({ 
  value, 
  onChange, 
  disabled = false, 
  placeholder = "Enter model name or select from list...",
  availableModels = []
}: ModelSelectorProps) {
  // Generate a unique datalist id based on component instance
  const datalistId = "model-presets-list";

  // Combine preset models with any fetched available models
  const allModelOptions = new Set([
    ...MODEL_PRESETS.map(p => p.value),
    ...availableModels
  ]);

  return (
    <div className="model-selector">
      <div className="model-selector-input-wrapper relative">
        <input
          id="model-input"
          type="text"
          list={datalistId}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder={placeholder}
          disabled={disabled}
          className="input w-full pr-10"
          aria-label="Model"
          aria-describedby="model-hint"
          aria-autocomplete="list"
          role="combobox"
        />
        <datalist id={datalistId} role="listbox">
          {/* Group presets by provider */}
          {Object.entries(MODEL_PRESETS_BY_PROVIDER).map(([provider, presets]) => (
            <optgroup key={provider} label={provider}>
              {presets.map((preset) => (
                <option key={preset.value} value={preset.value}>
                  {preset.label}
                </option>
              ))}
            </optgroup>
          ))}
          {/* Add any fetched models that aren't in presets */}
          {availableModels.length > 0 && (
            <optgroup label="Available from API">
              {availableModels
                .filter(model => !MODEL_PRESETS.some(p => p.value === model))
                .map((model) => (
                  <option key={model} value={model}>
                    {model}
                  </option>
                ))}
            </optgroup>
          )}
        </datalist>
        <ChevronDown 
          className="dropdown-arrow absolute right-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400 pointer-events-none" 
        />
      </div>
      <span id="model-hint" className="sr-only">
        Type a model name or select from the dropdown list
      </span>
    </div>
  );
}

export default ModelSelector;
