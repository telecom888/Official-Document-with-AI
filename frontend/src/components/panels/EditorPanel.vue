<script setup>
defineProps({
  editorText: { type: String, required: true },
  originalHtml: { type: String, required: true },
  suggestions: { type: Array, required: true }
})

const emit = defineEmits(['update:editor-text'])
</script>

<template>
  <div class="panel">
    <div class="panel-head">
      <div class="section-title">原文与编辑</div>
      <div class="section-tip">上传解析结果和生成结果都可在此二次调整，再交给系统继续整理版式。</div>
    </div>
    <el-input
      :model-value="editorText"
      type="textarea"
      :rows="15"
      @update:model-value="emit('update:editor-text', $event)"
    />
    <div class="dual-preview">
      <div class="sub-panel">
        <div class="sub-title">原文预览</div>
        <div class="html-preview" v-html="originalHtml" />
      </div>
      <div class="sub-panel">
        <div class="sub-title">结构建议</div>
        <div class="suggestion-list">
          <template v-if="suggestions.length">
            <div v-for="(item, index) in suggestions" :key="`${item}-${index}`" class="suggestion-item">{{ item }}</div>
          </template>
          <div v-else class="empty-text">处理建议将在完成识别后显示。</div>
        </div>
      </div>
    </div>
  </div>
</template>
