<script setup>
import { ref } from 'vue'
import AppHeader from './components/layout/AppHeader.vue'
import AppSidebar from './components/layout/AppSidebar.vue'
import EditorPanel from './components/panels/EditorPanel.vue'
import InputPanel from './components/panels/InputPanel.vue'
import PreviewPanel from './components/panels/PreviewPanel.vue'
import ProgressPanel from './components/panels/ProgressPanel.vue'
import SettingsPanel from './components/panels/SettingsPanel.vue'
import { useDocumentWorkflow } from './composables/useDocumentWorkflow'

const workflow = useDocumentWorkflow()
const {
  prompt,
  originalHtml,
  progress,
  processing,
  activeSteps,
  partialTitle,
  promptSummary,
  modelPreview,
  processingSource,
  streamMode,
  suggestions,
  systemStatus,
  aiConfigSaved,
  editorText,
  settings,
  aiConfig,
  documentOptions,
  documentTypeOptions,
  renderedResultHtml,
  onUpload,
  composeFromPrompt,
  generateFromPrompt,
  startStreamingLayout,
  exportFile,
  fillExamplePrompt,
  saveAiConfig,
  verifyServiceConfig,
  resetSettings
} = workflow

const activeSection = ref('input')

const setPrompt = (value) => {
  prompt.value = value
}

const setEditorText = (value) => {
  editorText.value = value
}

const setDocumentOptions = (value) => {
  Object.assign(documentOptions, value)
}

const navigateTo = (section) => {
  activeSection.value = section
  const element = document.getElementById(`section-${section}`)
  if (element) {
    element.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }
}
</script>

<template>
  <div class="app-shell">
    <AppHeader :system-status="systemStatus" :ai-config="aiConfig" :document-options="documentOptions" />

    <div class="layout">
      <AppSidebar
        :system-status="systemStatus"
        :ai-config="aiConfig"
        :active-section="activeSection"
        :ai-config-saved="aiConfigSaved"
        @fill-example="fillExamplePrompt"
        @navigate="navigateTo"
        @save-ai-config="saveAiConfig"
        @verify-service="verifyServiceConfig"
      />

      <main class="content">
        <div id="section-input">
          <InputPanel
            :prompt="prompt"
            :processing="processing"
            :stream-mode="streamMode"
            :document-options="documentOptions"
            :document-type-options="documentTypeOptions"
            @update:prompt="setPrompt"
            @update:document-options="setDocumentOptions"
            @upload="onUpload"
            @compose="composeFromPrompt"
            @generate="generateFromPrompt"
            @layout="startStreamingLayout"
          />
        </div>

        <div id="section-progress">
          <ProgressPanel
            :progress="progress"
            :processing="processing"
            :stream-mode="streamMode"
            :partial-title="partialTitle"
            :prompt-summary="promptSummary"
            :model-preview="modelPreview"
            :processing-source="processingSource"
            :active-steps="activeSteps"
          />
        </div>

        <section id="section-settings" class="workspace-grid">
          <EditorPanel
            :editor-text="editorText"
            :original-html="originalHtml"
            :suggestions="suggestions"
            @update:editor-text="setEditorText"
          />

          <SettingsPanel
            :settings="settings"
            @reset="resetSettings"
            @export="exportFile"
          />
        </section>

        <div id="section-preview">
          <PreviewPanel :rendered-result-html="renderedResultHtml" />
        </div>
      </main>
    </div>
  </div>
</template>
