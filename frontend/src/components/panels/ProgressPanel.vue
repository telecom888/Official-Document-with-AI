<script setup>
defineProps({
  progress: { type: Number, required: true },
  processing: { type: Boolean, required: true },
  streamMode: { type: String, required: true },
  partialTitle: { type: String, default: '' },
  promptSummary: { type: String, default: '' },
  modelPreview: { type: String, default: '' },
  processingSource: { type: String, default: '' },
  activeSteps: { type: Array, required: true }
})
</script>

<template>
  <section class="panel progress-panel">
    <div class="panel-head">
      <div class="section-title">办理进度状态</div>
      <div class="stream-badge">{{ streamMode }}</div>
    </div>
    <el-progress :percentage="progress" :status="processing ? '' : 'success'" color="#c52a2a" />
    <div class="progress-meta">
      <span>当前状态：{{ processing ? '处理中' : '待命 / 已完成' }}</span>
      <span v-if="processingSource">本次使用：{{ processingSource }}</span>
      <span v-if="partialTitle">当前识别标题：{{ partialTitle }}</span>
      <span v-if="promptSummary">描述摘要：{{ promptSummary }}</span>
    </div>
    <div v-if="modelPreview" class="model-preview-box">
      <div class="sub-title">办理过程摘录</div>
      <pre class="model-preview-text">{{ modelPreview }}</pre>
    </div>
    <div class="step-list">
      <span v-for="(step, index) in activeSteps" :key="`${step}-${index}`" class="step-chip">{{ step }}</span>
    </div>
  </section>
</template>
