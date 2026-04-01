<script setup>
defineProps({
  prompt: { type: String, required: true },
  processing: { type: Boolean, required: true },
  streamMode: { type: String, required: true },
  documentOptions: { type: Object, required: true },
  documentTypeOptions: { type: Array, required: true }
})

const emit = defineEmits([
  'update:prompt',
  'update:document-options',
  'upload',
  'generate',
  'layout',
  'compose'
])
</script>

<template>
  <section class="panel hero-panel">
    <div class="panel-head">
      <div>
        <div class="section-title">输入与成稿</div>
        <div class="section-tip">支持上传 DOCX，也支持按业务描述起草普通公文或红头文件。</div>
      </div>
      <div class="stream-badge">{{ streamMode }}</div>
    </div>

    <div class="compose-options">
      <div class="option-card">
        <span class="option-label">版式模式</span>
        <el-radio-group
          :model-value="documentOptions.formatMode"
          class="mode-switch"
          @update:model-value="emit('update:document-options', { ...documentOptions, formatMode: $event })"
        >
          <el-radio-button label="official">普通公文</el-radio-button>
          <el-radio-button label="redhead">红头文件</el-radio-button>
        </el-radio-group>
      </div>
      <div class="option-card">
        <span class="option-label">公文文种</span>
        <el-select
          :model-value="documentOptions.documentType"
          class="doc-type-select"
          @update:model-value="emit('update:document-options', { ...documentOptions, documentType: $event })"
        >
          <el-option
            v-for="item in documentTypeOptions"
            :key="item.value"
            :label="item.label"
            :value="item.value"
          />
        </el-select>
      </div>
    </div>

    <el-row :gutter="18" class="input-row">
      <el-col :span="15">
        <el-input
          :model-value="prompt"
          type="textarea"
          :rows="9"
          resize="none"
          class="prompt-textarea"
          placeholder="请输入办文背景、标题、主送机关、文号、日期、正文要点等信息。系统可按所选模式起草文稿并整理版式。"
          @update:model-value="emit('update:prompt', $event)"
        />
      </el-col>
      <el-col :span="9" class="actions-col">
        <el-upload
          drag
          :auto-upload="false"
          accept=".docx"
          :show-file-list="false"
          class="upload-dropzone"
          :on-change="(file) => emit('upload', file)"
        >
          <div class="upload-badge">DOCX</div>
          <div class="upload-title">拖拽文件到此处，或点击上传</div>
          <div class="upload-subtitle">上传后将提取正文、标题和层级内容，保留基础预览。</div>
        </el-upload>

        <div class="button-row action-buttons">
          <el-button class="primary-action" type="danger" :loading="processing && streamMode === '一键成稿'" @click="emit('compose')">
            一键成稿
          </el-button>
          <el-button class="secondary-action" type="danger" plain :loading="processing && streamMode === '文稿拟制'" @click="emit('generate')">
            文稿拟制
          </el-button>
          <el-button class="secondary-action" type="primary" plain :loading="processing && streamMode === '格式整理'" @click="emit('layout')">
            格式整理
          </el-button>
        </div>
      </el-col>
    </el-row>
  </section>
</template>
