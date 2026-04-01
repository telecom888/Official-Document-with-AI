<script setup>
defineProps({
  systemStatus: { type: Object, required: true },
  aiConfig: { type: Object, required: true },
  documentOptions: { type: Object, required: false, default: () => ({ formatMode: 'official' }) }
})
</script>

<template>
  <header class="topbar">
    <div>
      <div class="brand">党政机关公文智能处理系统</div>
      <div class="brand-subtitle">公文起草、要素识别、国标排版、导出打印一体化处理</div>
    </div>
    <div class="topbar-meta">
      <div>国标：GB/T 9704-2012</div>
      <div>当前模式：{{ documentOptions.formatMode === 'redhead' ? '红头文件' : '普通公文' }}</div>
      <div>当前服务：{{ aiConfig.model || systemStatus.model || 'deepseek-chat' }}</div>
    </div>
  </header>
</template>
