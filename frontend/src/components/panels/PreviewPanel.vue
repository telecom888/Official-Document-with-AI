<script setup>
defineProps({
  renderedResultHtml: { type: String, required: true }
})
</script>

<template>
  <section class="panel">
    <div class="panel-head">
      <div class="section-title">版式预览</div>
      <div class="section-tip">按照国标参数与自定义设置渲染排版结果。</div>
    </div>
    <div class="formatted-preview" v-html="renderedResultHtml" />
  </section>
</template>
