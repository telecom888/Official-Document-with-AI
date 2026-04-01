<script setup>
defineProps({
  systemStatus: { type: Object, required: true },
  aiConfig: { type: Object, required: true },
  activeSection: { type: String, required: true },
  aiConfigSaved: { type: Boolean, required: true }
})

const emit = defineEmits(['fill-example', 'navigate', 'save-ai-config', 'verify-service'])
</script>

<template>
  <aside class="sidebar">
    <div class="menu-title">功能分区</div>
    <button class="menu-item" :class="{ active: activeSection === 'input' }" @click="emit('navigate', 'input')">公文处理中心</button>
    <button class="menu-item" :class="{ active: activeSection === 'progress' }" @click="emit('navigate', 'progress')">办理进度监控</button>
    <button class="menu-item" :class="{ active: activeSection === 'settings' }" @click="emit('navigate', 'settings')">排版参数控制</button>
    <button class="menu-item" :class="{ active: activeSection === 'preview' }" @click="emit('navigate', 'preview')">导出与打印</button>

    <div class="status-card">
      <div class="status-title">服务状态</div>
      <div class="status-item">处理服务：{{ systemStatus.status }}</div>
      <div class="status-item">默认服务：{{ systemStatus.model || 'deepseek-chat' }}</div>
      <div class="status-item">参数填写：{{ systemStatus.supportsClientConfig ? '支持页面填写' : '不支持' }}</div>
      <el-button type="danger" plain size="small" @click="emit('fill-example')">填入示例描述</el-button>
    </div>

    <div class="status-card">
      <div class="status-title">服务参数</div>
      <div class="status-item">当前状态：{{ aiConfigSaved ? '已持久化保存' : '未保存' }}</div>
      <div class="config-field">
        <span>服务名称</span>
        <el-input v-model="aiConfig.model" placeholder="例如 deepseek-chat" />
      </div>
      <div class="config-field">
        <span>服务地址</span>
        <el-input v-model="aiConfig.baseUrl" placeholder="https://api.deepseek.com" />
      </div>
      <div class="config-field">
        <span>访问口令</span>
        <el-input v-model="aiConfig.apiKey" type="password" show-password placeholder="由前端用户自行填写" />
      </div>
      <div class="button-row">
        <el-button type="danger" size="small" @click="emit('save-ai-config')">保存配置</el-button>
        <el-button size="small" @click="emit('verify-service')">校验服务</el-button>
      </div>
    </div>
  </aside>
</template>
