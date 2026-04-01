import { computed, onBeforeUnmount, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api, { API_BASE } from '../api.js'

const DOCUMENT_TYPES = [
  'auto',
  '决议',
  '决定',
  '命令（令）',
  '公报',
  '公告',
  '通告',
  '意见',
  '通知',
  '通报',
  '报告',
  '请示',
  '批复',
  '议案',
  '函',
  '纪要'
]

const escapeHtml = (value) => String(value || '')
  .replaceAll('&', '&amp;')
  .replaceAll('<', '&lt;')
  .replaceAll('>', '&gt;')
  .replaceAll('"', '&quot;')
  .replaceAll("'", '&#39;')

export function useDocumentWorkflow() {
  const prompt = ref('')
  const originalHtml = ref('<p>请上传 DOCX，或输入业务描述起草公文。</p>')
  const originalText = ref('')
  const structuredResult = ref(null)
  const progress = ref(0)
  const processing = ref(false)
  const activeSteps = ref([])
  const partialTitle = ref('')
  const promptSummary = ref('')
  const modelPreview = ref('')
  const processingSource = ref('')
  const streamMode = ref('未启动')
  const suggestions = ref([])
  const systemStatus = ref({ status: 'unknown', aiConfigured: false, model: '' })
  const aiConfigSaved = ref(false)
  const editorText = ref('')
  let activeSource = null

  const aiConfig = reactive({
    apiKey: '',
    model: 'deepseek-chat',
    baseUrl: 'https://api.deepseek.com'
  })

  const documentOptions = reactive({
    formatMode: 'official',
    documentType: 'auto'
  })

  const settings = reactive({
    top_margin: 37,
    bottom_margin: 35,
    left_margin: 28,
    right_margin: 26,
    body_font_size: 16,
    title_font_size: 22,
    line_spacing: 28,
    paragraph_indent: 2
  })

  const defaultSettings = { ...settings }

  const documentTypeOptions = DOCUMENT_TYPES.map((value) => ({
    label: value === 'auto' ? '自动判断' : value,
    value
  }))

  const modeLabel = computed(() => (
    documentOptions.formatMode === 'redhead' ? '红头文件' : '普通公文'
  ))

  const buildHeaderMark = (result) => {
    const authority = result?.issuingAuthority || '发文机关'
    const docType = result?.documentType || documentOptions.documentType || '通知'
    if (['公告', '通告', '公报', '纪要'].includes(docType)) return `${authority}${docType}`
    if (docType === '命令（令）') return `${authority}命令`
    return `${authority}文件`
  }

  const renderedResultHtml = computed(() => {
    if (!structuredResult.value) {
      return '<p>版式预览将在这里显示。</p>'
    }

    const result = structuredResult.value
    const headerMark = documentOptions.formatMode === 'redhead'
      ? `<div class="doc-header-mark">${escapeHtml(buildHeaderMark(result))}</div>`
      : ''
    const documentNumber = result.documentNumber
      ? `<p class="document-number">${escapeHtml(result.documentNumber)}</p>`
      : ''
    const headerLine = documentOptions.formatMode === 'redhead'
      ? '<div class="doc-header-line"></div>'
      : ''
    const body = (result.body || [])
      .map((item) => `<p class="${item.level || 'body'}">${escapeHtml(item.text || '')}</p>`)
      .join('')
    const attachments = (result.attachments || []).length
      ? `<p class="attachment-line">附件：${escapeHtml(result.attachments.join('；'))}</p>`
      : ''
    const authority = result.issuingAuthority
      ? `<p class="authority">${escapeHtml(result.issuingAuthority)}</p>`
      : ''

    return `
      <article class="doc-preview-sheet ${documentOptions.formatMode === 'redhead' ? 'redhead-mode' : 'official-mode'}">
        ${headerMark}
        ${documentOptions.formatMode === 'redhead'
          ? `${documentNumber}${headerLine}<h1>${escapeHtml(result.title || '')}</h1>`
          : `<h1>${escapeHtml(result.title || '')}</h1>${documentNumber}`
        }
        <p class="recipient">${escapeHtml(result.recipients || '')}</p>
        ${body}
        ${attachments}
        ${authority}
        <p class="date">${escapeHtml(result.date || '')}</p>
      </article>
    `
  })

  const resetProgress = () => {
    progress.value = 0
    partialTitle.value = ''
    promptSummary.value = ''
    modelPreview.value = ''
    processingSource.value = ''
    activeSteps.value = []
  }

  const closeActiveSource = () => {
    if (activeSource) {
      activeSource.close()
      activeSource = null
    }
  }

  const getAiConfigPayload = () => ({
    apiKey: String(aiConfig.apiKey || '').trim(),
    model: String(aiConfig.model || '').trim(),
    baseUrl: String(aiConfig.baseUrl || '').trim()
  })

  const getDocumentOptionsPayload = () => ({
    formatMode: documentOptions.formatMode,
    documentType: documentOptions.documentType
  })

  const refreshSystemStatus = async () => {
    try {
      const { data } = await api.get('/api/health')
      systemStatus.value = data.data
      if (!aiConfig.model && data.data.model) {
        aiConfig.model = data.data.model
      }
    } catch {
      systemStatus.value = { status: 'error', aiConfigured: false, model: '' }
    }
  }

  const loadAiConfig = async () => {
    try {
      const { data } = await api.get('/api/service/config')
      if (data?.data?.aiConfig) {
        Object.assign(aiConfig, data.data.aiConfig)
      }
      aiConfigSaved.value = Boolean(data?.data?.saved)
    } catch {
      aiConfigSaved.value = false
    }
  }

  const fetchHealth = async () => {
    await Promise.all([loadAiConfig(), refreshSystemStatus()])
  }

  const buildOriginalHtml = (text) => {
    const lines = String(text || '').split('\n').filter(Boolean)
    return lines.map((line, index) => index === 0
      ? `<h2>${escapeHtml(line)}</h2>`
      : `<p>${escapeHtml(line)}</p>`).join('')
  }

  const readSseStream = async (response, handlers) => {
    if (!response.ok || !response.body) {
      throw new Error(`HTTP ${response.status}`)
    }

    const processRawEvent = (rawEvent) => {
      if (!rawEvent.trim()) return
      const lines = rawEvent.split('\n')
      let eventName = 'message'
      let data = ''
      for (const line of lines) {
        if (line.startsWith('event:')) eventName = line.slice(6).trim()
        if (line.startsWith('data:')) data += line.slice(5).trim()
      }
      if (!data) return
      handlers[eventName]?.(JSON.parse(data))
    }

    const reader = response.body.getReader()
    const decoder = new TextDecoder('utf-8')
    let buffer = ''

    while (true) {
      const { done, value } = await reader.read()
      if (done) {
        processRawEvent(buffer)
        break
      }
      buffer += decoder.decode(value, { stream: true })
      const events = buffer.split('\n\n')
      buffer = events.pop() || ''
      for (const rawEvent of events) {
        processRawEvent(rawEvent)
      }
    }
  }

  const applyStructuredResult = (payload) => {
    structuredResult.value = payload
    suggestions.value = payload.suggestions || []
    processingSource.value = payload.processingSource || processingSource.value
  }

  const applyGeneratedDocument = (result) => {
    originalText.value = [
      result.documentNumber,
      result.title,
      result.recipients,
      ...(result.body || []).map((item) => item.text),
      ...(result.attachments || []).length ? [`附件：${result.attachments.join('；')}`] : [],
      result.issuingAuthority,
      result.date
    ].filter(Boolean).join('\n')

    editorText.value = originalText.value
    originalHtml.value = buildOriginalHtml(originalText.value)
  }

  const handleStreamStart = (label) => {
    closeActiveSource()
    processing.value = true
    streamMode.value = label
    resetProgress()
  }

  const bindStream = async (url, payload, onCompleteMessage, onCompleteExtra) => {
    const response = await fetch(API_BASE + url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    })

    await readSseStream(response, {
      start: () => {
        activeSteps.value.push('任务已启动')
      },
      progress: (data) => {
        progress.value = data.progress
        activeSteps.value.push(data.step)
      },
      partial: (data) => {
        if (data.title) partialTitle.value = data.title
        if (data.promptSummary) promptSummary.value = data.promptSummary
        if (data.modelPreview) modelPreview.value = data.modelPreview
        if (data.processingSource) processingSource.value = data.processingSource
      },
      complete: (payloadData) => {
        applyStructuredResult(payloadData)
        onCompleteExtra?.(payloadData)
        processing.value = false
        progress.value = 100
        ElMessage.success(onCompleteMessage)
      },
      error: (data) => {
        processing.value = false
        ElMessage.error(data.message || '处理失败，请检查服务参数配置。')
      }
    })
  }

  const onUpload = async (uploadFile) => {
    try {
      closeActiveSource()
      const formData = new FormData()
      formData.append('file', uploadFile.raw)
      const { data } = await api.post('/api/upload', formData)
      originalHtml.value = data.data.html
      originalText.value = data.data.plainText
      editorText.value = data.data.plainText
      streamMode.value = '已解析上传文件'
      suggestions.value = []
      ElMessage.success('文档解析完成')
    } catch {
      ElMessage.error('上传解析失败')
    }
  }

  const generateFromPrompt = async () => {
    if (!prompt.value.trim()) {
      ElMessage.warning('请输入公文描述')
      return
    }

    handleStreamStart('文稿拟制')
    structuredResult.value = null
    suggestions.value = []
    try {
      await bindStream(
        '/api/generate/stream',
        { prompt: prompt.value, aiConfig: getAiConfigPayload(), documentOptions: getDocumentOptionsPayload() },
        '公文草稿生成完成',
        applyGeneratedDocument
      )
    } catch {
      processing.value = false
      ElMessage.error('拟稿请求失败')
    }
  }

  const composeFromPrompt = async () => {
    if (!prompt.value.trim()) {
      ElMessage.warning('请输入公文描述')
      return
    }

    handleStreamStart('一键成稿')
    structuredResult.value = null
    suggestions.value = []
    try {
      await bindStream(
        '/api/compose/stream',
        { prompt: prompt.value, aiConfig: getAiConfigPayload(), documentOptions: getDocumentOptionsPayload() },
        '一键成稿完成',
        applyGeneratedDocument
      )
    } catch {
      processing.value = false
      ElMessage.error('成稿请求失败')
    }
  }

  const startStreamingLayout = async () => {
    const text = editorText.value.trim() || originalText.value.trim()
    if (!text) {
      ElMessage.warning('请先上传文件或生成公文草稿')
      return
    }

    handleStreamStart('格式整理')
    structuredResult.value = null
    suggestions.value = []
    try {
      await bindStream(
        '/api/ai/layout/stream',
        { text, aiConfig: getAiConfigPayload(), documentOptions: getDocumentOptionsPayload() },
        '格式整理完成'
      )
    } catch {
      processing.value = false
      ElMessage.error('整理请求失败')
    }
  }

  const exportFile = async (type) => {
    if (!structuredResult.value) {
      ElMessage.warning('暂无可导出的排版结果')
      return
    }

    const payload = {
      structured: {
        ...structuredResult.value,
        documentType: structuredResult.value.documentType || (documentOptions.documentType === 'auto' ? '' : documentOptions.documentType)
      },
      settings: { ...settings, format_mode: documentOptions.formatMode, document_type: documentOptions.documentType }
    }

    try {
      ElMessage.info('正在生成文件...')
      const response = await api.post(
        `/api/export/${type}`,
        payload,
        { responseType: 'blob' }
      )
      const blob = new Blob([response.data])
      const objectUrl = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = objectUrl
      link.download = type === 'pdf' ? 'gov-document.pdf' : 'gov-document.docx'
      link.click()
      URL.revokeObjectURL(objectUrl)
      ElMessage.success(`已导出 ${type.toUpperCase()} 文件`)
    } catch (e) {
      console.error(e)
      const errorMsg = e?.response?.data?.message || e?.message || `导出 ${type.toUpperCase()} 失败`
      ElMessage.error(errorMsg)
    }
  }

  const fillExamplePrompt = () => {
    prompt.value = '请起草一份关于开展年度重点工作督办的通知，主送机关为各处室和直属单位，说明工作目标、时间安排、报送要求和责任分工。'
  }

  const saveAiConfig = async () => {
    try {
      const { data } = await api.post('/api/service/config', { aiConfig: getAiConfigPayload() })
      if (data?.data?.aiConfig) {
        Object.assign(aiConfig, data.data.aiConfig)
      }
      aiConfigSaved.value = Boolean(data?.data?.saved)
      ElMessage.success('服务参数已持久化保存到本地')
      await refreshSystemStatus()
    } catch {
      ElMessage.error('保存服务参数失败')
    }
  }

  const verifyServiceConfig = async () => {
    const payload = getAiConfigPayload()
    if (!payload.apiKey) {
      ElMessage.warning('请先填写访问口令（API Key）')
      return false
    }
    if (!payload.baseUrl) {
      ElMessage.warning('请先填写服务地址（Base URL）')
      return false
    }
    if (!payload.model) {
      ElMessage.warning('请先填写服务名称（Model）')
      return false
    }
    try {
      const { data } = await api.post('/api/service/verify', { aiConfig: payload })
      ElMessage.success(`服务连通校验通过：${data.data.message}`)
      return true
    } catch (error) {
      const responseData = error?.response?.data?.data
      const message = responseData?.message || error?.response?.data?.message || '服务连通校验失败'
      const received = responseData?.received
      if (received) {
        ElMessage.error(
          `${message} 已接收情况：服务名称=${received.hasModel ? '是' : '否'}，服务地址=${received.hasBaseUrl ? '是' : '否'}，访问口令=${received.hasApiKey ? '是' : '否'}`
        )
      } else {
        ElMessage.error(message)
      }
      return false
    }
  }

  const resetSettings = () => {
    Object.assign(settings, defaultSettings)
  }

  fetchHealth()
  onBeforeUnmount(() => closeActiveSource())

  return {
    prompt,
    originalHtml,
    originalText,
    structuredResult,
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
    modeLabel,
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
  }
}
