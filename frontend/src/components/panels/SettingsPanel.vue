<script setup>
defineProps({
  settings: { type: Object, required: true }
})

const emit = defineEmits(['reset', 'export'])
</script>

<template>
  <div class="panel">
    <div class="panel-head">
      <div class="section-title">排版参数</div>
      <el-button text type="danger" @click="emit('reset')">恢复国标默认</el-button>
    </div>
    <div class="settings-grid">
      <label>上边距（mm）<el-input-number v-model="settings.top_margin" :min="20" :max="60" /></label>
      <label>下边距（mm）<el-input-number v-model="settings.bottom_margin" :min="20" :max="60" /></label>
      <label>左边距（mm）<el-input-number v-model="settings.left_margin" :min="20" :max="40" /></label>
      <label>右边距（mm）<el-input-number v-model="settings.right_margin" :min="20" :max="40" /></label>
      <label>正文字号（pt）<el-input-number v-model="settings.body_font_size" :min="12" :max="20" /></label>
      <label>标题字号（pt）<el-input-number v-model="settings.title_font_size" :min="18" :max="28" /></label>
      <label>固定行距（pt）<el-input-number v-model="settings.line_spacing" :min="24" :max="36" /></label>
      <label>首行缩进（字）<el-input-number v-model="settings.paragraph_indent" :min="0" :max="4" /></label>
    </div>

    <div class="metrics-grid">
      <div class="metric-card">
        <div class="metric-label">版心宽度</div>
        <div class="metric-value">{{ 210 - settings.left_margin - settings.right_margin }} mm</div>
      </div>
      <div class="metric-card">
        <div class="metric-label">版心高度</div>
        <div class="metric-value">{{ 297 - settings.top_margin - settings.bottom_margin }} mm</div>
      </div>
    </div>

    <div class="button-row export-row">
      <el-button type="danger" @click="emit('export', 'docx')">导出 DOCX</el-button>
      <el-button type="warning" @click="emit('export', 'pdf')">导出 PDF</el-button>
    </div>
  </div>
</template>
