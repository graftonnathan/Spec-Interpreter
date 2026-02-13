export interface ModelPreset {
  value: string;
  label: string;
  provider: string;
}

export const MODEL_PRESETS: ModelPreset[] = [
  // OpenAI
  { value: "gpt-4", label: "GPT-4", provider: "OpenAI" },
  { value: "gpt-4-turbo", label: "GPT-4 Turbo", provider: "OpenAI" },
  { value: "gpt-4-turbo-preview", label: "GPT-4 Turbo Preview", provider: "OpenAI" },
  { value: "gpt-3.5-turbo", label: "GPT-3.5 Turbo", provider: "OpenAI" },
  
  // Anthropic
  { value: "claude-3-opus", label: "Claude 3 Opus", provider: "Anthropic" },
  { value: "claude-3-sonnet", label: "Claude 3 Sonnet", provider: "Anthropic" },
  { value: "claude-3-haiku", label: "Claude 3 Haiku", provider: "Anthropic" },
  { value: "claude-3-5-sonnet", label: "Claude 3.5 Sonnet", provider: "Anthropic" },
  
  // Local/Ollama
  { value: "llama2", label: "Llama 2", provider: "Local/Ollama" },
  { value: "mistral", label: "Mistral", provider: "Local/Ollama" },
  { value: "codellama", label: "CodeLlama", provider: "Local/Ollama" },
  { value: "llama3", label: "Llama 3", provider: "Local/Ollama" },
  { value: "mixtral", label: "Mixtral", provider: "Local/Ollama" },
];

export const MODEL_PRESETS_BY_PROVIDER = MODEL_PRESETS.reduce((acc, preset) => {
  if (!acc[preset.provider]) {
    acc[preset.provider] = [];
  }
  acc[preset.provider].push(preset);
  return acc;
}, {} as Record<string, ModelPreset[]>);
