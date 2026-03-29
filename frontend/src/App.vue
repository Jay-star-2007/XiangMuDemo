<script setup>
import { ref, onMounted, nextTick, h, computed } from 'vue' 
import axios from 'axios'
import * as echarts from 'echarts'
import html2canvas from 'html2canvas'
import jsPDF from 'jspdf'
import { ElConfigProvider, ElMessage, ElMessageBox } from 'element-plus'
import zhCn from 'element-plus/dist/locale/zh-cn.mjs'
import 'element-plus/es/components/message/style/css'
import 'element-plus/es/components/message-box/style/css'

// 引入图标
import { Search, Download, Tickets, TrendCharts, DataAnalysis, RefreshLeft, View } from '@element-plus/icons-vue' 

import xmLogo from './assets/xm_logo.jpg'

const productName = ref('橡木二号')
const benchmark = ref('') 
const dateMode = ref('none') 
const excessMode = ref('div') 

// 日期状态拆分
const customStartDate = ref('') 
const rangeStart = ref('') 
const rangeEnd = ref('') 

const loading = ref(false)
const reportData = ref(null)
const chartContainer = ref(null)
let myChart = null

// 导出状态标记
const isExporting = ref(false) 

const productOptions = ref([])
const benchmarkOptions = ref([])

const isTableVisible = ref(true)
const isChartVisible = ref(true)
const isInfoVisible = ref(true)

const hiddenRowIndices = ref(new Set())
const hiddenInfoRowIndices = ref(new Set())

// 计算属性：获取被隐藏行的详细信息列表（收益表）
const hiddenRowsList = computed(() => {
  if (!reportData.value || !reportData.value.summary) return []
  return Array.from(hiddenRowIndices.value)
    .sort((a, b) => a - b)
    .map(index => ({
      index: index,
      label: reportData.value.summary[index].metric 
    }))
})

// 计算属性：获取被隐藏行的详细信息列表（基本信息表）
const hiddenInfoRowsList = computed(() => {
  const labels = [
    '基金管理人/投资策略',
    '基金托管人/投资经理',
    '销售机构/存续期限',
    '开放规则',
    '成立时间/最新总规模',
    '最新单位净值/累计净值'
  ]
  return Array.from(hiddenInfoRowIndices.value)
    .sort((a, b) => a - b)
    .map(index => ({
      index: index,
      label: labels[index] || `行 ${index + 1}`
    }))
})

// 辅助函数：处理文本加粗（针对“备注：”和“免责声明：”）
const formatContent = (text, prefix) => {
  if (!text) return ''
  const regex = new RegExp(`^(${prefix}[:：]?)`)
  if (regex.test(text)) {
    return text.replace(regex, '<b style="color: #333;">$1</b>')
  }
  return text
}

// === 修复的核心部分：添加切换显示/隐藏的函数 ===
const toggleRowVisibility = (index) => {
  const newSet = new Set(hiddenRowIndices.value)
  if (newSet.has(index)) {
    newSet.delete(index) // 如果已隐藏，则移除（即显示）
  } else {
    newSet.add(index)    // 如果未隐藏，则添加（即隐藏）
  }
  // 重新赋值以触发响应式更新
  hiddenRowIndices.value = newSet
}

const toggleInfoRowVisibility = (index) => {
  const newSet = new Set(hiddenInfoRowIndices.value)
  if (newSet.has(index)) {
    newSet.delete(index)
  } else {
    newSet.add(index)
  }
  hiddenInfoRowIndices.value = newSet
}

// 恢复所有隐藏行
const restoreAllRows = () => {
  hiddenRowIndices.value.clear()
  ElMessage.success('已恢复所有收益表行')
}

const restoreAllInfoRows = () => {
  hiddenInfoRowIndices.value.clear()
  ElMessage.success('已恢复所有基本信息行')
}

// 计算属性：图表标题
const chartTitle = computed(() => {
  if (!reportData.value || !reportData.value.info || !reportData.value.info.fund_name) {
    return '业绩表现和总规模情况'
  }
  const name = reportData.value.info.fund_name
  const index = name.indexOf('号')
  if (index !== -1) {
    return name.substring(0, index + 1) + '业绩表现和总规模情况'
  }
  return name + '业绩表现和总规模情况'
})

const fetchOptions = async (retryCount = 0) => {
  try {
    const response = await axios.get('/api/options')
    productOptions.value = response.data.products
    
    if (productOptions.value && productOptions.value.length > 0) {
       productName.value = productOptions.value[0].value
    }
    
    benchmarkOptions.value = [
      { label: '万得全A等权指数(无超额对比)', value: '' },
      ...response.data.benchmarks
    ]
  } catch (error) {
    console.error(`Error fetching options (attempt ${retryCount + 1}):`, error)
    if (retryCount < 3) {
      setTimeout(() => {
        fetchOptions(retryCount + 1)
      }, 1000)
    } else {
      ElMessage.error('选项数据加载失败，请刷新重试')
    }
  }
}

onMounted(() => {
  fetchOptions()
})

const fetchReport = async () => {
  loading.value = true
  reportData.value = null
  try {
    const payload = {
      product_name: productName.value,
      benchmark_index: benchmark.value || null,
      mode: dateMode.value,
      excess_mode: excessMode.value
    }
    
    if (dateMode.value === 'start_date') {
        if (!customStartDate.value) {
            ElMessage.warning({ message: '请先选择运作起始日期', grouping: true, showClose: true })
            loading.value = false
            return
        }
        payload.start_date = customStartDate.value
    } else if (dateMode.value === 'date_range') {
        if (!rangeStart.value || !rangeEnd.value) {
            ElMessage.warning({ message: '请完整选择开始日期和结束日期', grouping: true, showClose: true })
            loading.value = false
            return
        }
        if (new Date(rangeStart.value) > new Date(rangeEnd.value)) {
            ElMessage.warning({ message: '结束日期不能早于开始日期', grouping: true, showClose: true })
            loading.value = false
            return
        }
        payload.start_date = rangeStart.value
        payload.end_date = rangeEnd.value
    }

    const response = await axios.post('/api/report', payload)
    
    // 日期修正提示逻辑
    if (response.data.adjusted_dates) {
        const adj = response.data.adjusted_dates
        if (adj.start_date || adj.end_date) {
            const contentNodes = []
            contentNodes.push(
                h('div', {
                    style: { padding: '10px 12px', backgroundColor: '#fdf6ec', color: '#e6a23c', borderRadius: '6px', marginBottom: '15px', fontSize: '13px', lineHeight: '1.5', display: 'flex', alignItems: 'flex-start' }
                }, [
                    h('span', { style: 'margin-right: 6px; font-weight: bold; font-size: 14px;' }, ),
                    h('span', {}, '为了确保数据的准确性，系统已自动为您找到最近的有效交易日，请核对：')
                ])
            )
            const rowStyle = { display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '8px 12px', marginBottom: '8px', backgroundColor: '#f5f7fa', borderRadius: '6px', fontSize: '14px' }

            if (adj.start_date) {
                contentNodes.push(h('div', { style: rowStyle }, [
                        h('span', { style: 'color: #606266' }, '🚀 起始日为：'),
                        h('span', { style: 'color: #409eff; font-weight: bold; font-family: Monaco, monospace; background: #ecf5ff; padding: 2px 6px; border-radius: 4px;' }, adj.start_date)
                    ]))
            }
            if (adj.end_date) {
                contentNodes.push(h('div', { style: { ...rowStyle, marginBottom: '0' } }, [
                        h('span', { style: 'color: #606266' }, '🏁 结束日为：'),
                        h('span', { style: 'color: #67c23a; font-weight: bold; font-family: Monaco, monospace; background: #f0f9eb; padding: 2px 6px; border-radius: 4px;' }, adj.end_date)
                    ]))
            }

            ElMessageBox({
                title: '📅 日期自动修正',
                message: h('div', { style: 'padding: 5px 0' }, contentNodes),
                confirmButtonText: '知晓并继续',
                roundButton: true, center: true, draggable: true, type: 'success', closeOnClickModal: false
            })

            if (dateMode.value === 'start_date' && adj.start_date) customStartDate.value = adj.start_date
            else if (dateMode.value === 'date_range') {
                if (adj.start_date) rangeStart.value = adj.start_date
                if (adj.end_date) rangeEnd.value = adj.end_date
            }
        }
    }

    reportData.value = response.data
    hiddenRowIndices.value.clear()
    hiddenInfoRowIndices.value.clear()
    
    await nextTick()
    renderChart(response.data.charts)
  } catch (error) {
    console.error('Error fetching report:', error)
    ElMessage.error({
      message: '生成报告失败: ' + (error.response?.data?.error || error.message),
      duration: 5000, 
      showClose: true
    })
  } finally {
    loading.value = false
  }
}


// 获取不带括号的指数简称，用于表格表头
const shortBenchmarkName = computed(() => {
  if (!benchmark.value) return '对比指数'
  
  const option = benchmarkOptions.value.find(opt => opt.value === benchmark.value)
  if (!option) return '对比指数'
  
  const label = option.label
  // split 之后，加上 .trim() 去除字符串末尾可能存在的空格
  return label.split(/[(（]/)[0].trim()
})

// 计算属性：报告头部日期
// 优先使用后端返回的调整后结束日期 (adjusted_dates.end_date)，
// 如果不存在则降级使用产品最新日期 (info.latest_date_cn)
const headerDate = computed(() => {
  if (!reportData.value) return ''
  
  const adjEnd = reportData.value.adjusted_dates?.end_date
  if (adjEnd) {
    // adjEnd 格式为 YYYY-MM-DD
    const [year, month, day] = adjEnd.split('-')
    return `${year}年${parseInt(month)}月${parseInt(day)}日`
  }
  
  return reportData.value.info?.latest_date_cn || ''
})


const exportPDF = async () => {
  const element = document.querySelector('.report-content')
  if (!element) return

  // 1. 标记导出状态（隐藏按钮等）
  isExporting.value = true
  
  // 2. 记录当前原始样式，用于后续恢复
  const originalWidth = element.style.width
  const originalPadding = element.style.padding
  
  // 3. 定义一个固定的“基准宽度”。
  // 推荐使用 1200px (对应 CSS 的 max-width)，这样无论用户屏幕多小，
  // PDF 都会按 1200px 的宽屏布局生成，图表不会被挤压。
  const targetWidth = 1200 
  
  try {
    await nextTick() // 等待 isExporting 的 DOM 更新

    // 强制锁定 DOM 宽度 
    // 这解决了“缩放”导致布局变动的问题，也解决了小屏幕下导出排版错乱的问题
    element.style.width = `${targetWidth}px`
    // 稍微调整内边距以保证边缘不被切掉
    element.style.padding = '20px' 
    element.style.boxSizing = 'border-box'

    // 强制图表重绘 
    // 改变了父容器宽度后，必须重绘 ECharts，否则图表会变形或右侧截断
    if (myChart) {
      myChart.resize({ width: targetWidth - 40 }) // 减去 padding，左右各 25px
    }
    
    // 给一点缓冲时间让 ECharts 动画完成或 DOM 渲染稳定
    await new Promise(resolve => setTimeout(resolve, 500))

    // 配置 html2canvas 
    const canvas = await html2canvas(element, {
      scale: 2, // 固定缩放比例，保证清晰度，不受浏览器缩放影响
      width: targetWidth, // 告诉 canvas 截取这个宽度
      windowWidth: targetWidth, // 模拟浏览器窗口宽度
      useCORS: true,
      logging: false,
      scrollY: 0, // 防止页面滚动导致顶部空白
      scrollX: 0,
      x: 0,
      y: 0
    })

    const contentWidth = canvas.width
    const contentHeight = canvas.height

    // PDF 页面设置 (A4)
    const pdf = new jsPDF('p', 'pt', 'a4')
    const pageHeight = 841.89
    const pageWidth = 595.28
    const margin = 20 
    
    // 计算图片在 PDF 中的宽高 (保持比例适应 A4 宽度)
    const imgWidth = pageWidth - (margin * 2)
    const imgHeight = (contentHeight * imgWidth) / contentWidth
    
    // 处理分页或单页逻辑
    let position = margin
    
    // 如果图片高度超过一页（这里简单处理，若需复杂分页需循环裁剪）
    if (imgHeight > pageHeight - 40) {
       // 简单策略：如果太长就缩放或者允许跨页（当前逻辑是单页压缩或直接置入）
       // 如果你需要原样置入：
       pdf.addImage(canvas.toDataURL('image/png'), 'PNG', margin, position, imgWidth, imgHeight)
    } else {
       pdf.addImage(canvas.toDataURL('image/png'), 'PNG', margin, position, imgWidth, imgHeight)
    }

    pdf.save(`${productName.value || 'fund'}_report.pdf`)
    ElMessage.success('PDF 导出成功')

  } catch (error) {
    console.error('Export PDF failed:', error)
    ElMessage.error('导出PDF失败: ' + error.message)
  } finally {
    // 4. 恢复现场
    // 恢复原来的样式
    element.style.width = originalWidth
    element.style.padding = originalPadding
    
    // 等待 DOM 更新完成后再重置图表，确保宽度读取正确
    await nextTick()
    
    // 恢复图表大小为自适应
    if (myChart) {
       myChart.resize() 
    }
    
    // 恢复按钮显示
    isExporting.value = false
  }
}

const renderChart = () => {
  if (!chartContainer.value) return
  if (!reportData.value) return
  
  if (myChart) {
    myChart.dispose()
  }
  myChart = echarts.init(chartContainer.value)
  
  const charts = reportData.value.charts
  const productData = charts.product || []
  const dates = charts.dates || productData.map(item => item.tradingday_str || item.tradingday)
  
  const mapData = (sourceData, key) => {
    if (!sourceData || !sourceData.length) return []
    return sourceData.map(item => item[key] !== null ? item[key] : null)
  }

  const productValues = mapData(charts.product, 'new_net_value')
  const productAssets = mapData(charts.product, 'net_asset').map(val => val !== null ? (val / 10000).toFixed(2) : null)

  const series = [
    {
      name: (reportData.value.info && reportData.value.info.product_name) || '产品净值',
      type: 'line',
      data: productValues,
      showSymbol: false,
      smooth: false,
      connectNulls: true,
      yAxisIndex: 0,
      itemStyle: { color: 'red' },
      lineStyle: { width: 2, type: 'solid' }
    },
    {
      name: '基金总规模（右轴）',
      type: 'line',
      data: productAssets,
      showSymbol: false,
      smooth: true,
      connectNulls: true,
      yAxisIndex: 1,
      itemStyle: { color: '#5470c6' },
      areaStyle: { opacity: 0.6, color: '#5470c6' },
      lineStyle: { width: 0 }
    }
  ]
  
  // 核心修改逻辑开始
  if (benchmark.value) {
    // 1. 查找当前选中的指数对应的中文名称 (Label)
    const activeOption = benchmarkOptions.value.find(opt => opt.value === benchmark.value)
    const benchmarkName = activeOption ? activeOption.label : '对比指数'

    if (charts.benchmark && charts.benchmark.length) {
      series.push({
        name: benchmarkName, // 2. 这里不再写死 '对比指数'，而是使用变量
        type: 'line',
        data: mapData(charts.benchmark, 'net_value'),
        showSymbol: false,
        connectNulls: true,
        yAxisIndex: 0,
        itemStyle: { color: 'blue' },
        lineStyle: { width: 2, type: 'solid' }
      })
    }
    
    if (charts.excess && charts.excess.length) {
      series.push({
        name: '累计超额净值',
        type: 'line',
        data: mapData(charts.excess, 'excess_net_value'),
        showSymbol: false,
        connectNulls: true,
        yAxisIndex: 0,
        itemStyle: { color: '#FFD700' }, 
        lineStyle: { width: 2, type: 'solid' }
      })
    }
  } else {
    // 默认情况保持不变
    if (charts.index_default && charts.index_default.length) {
      series.push({
        name: '万得全A等权指数',
        type: 'line',
        data: mapData(charts.index_default, 'net_value'),
        showSymbol: false,
        connectNulls: true,
        yAxisIndex: 0,
        itemStyle: { color: 'blue' },
        lineStyle: { width: 2, type: 'solid' }
      })
    }
  }

  // 增加 padding 防止左侧坐标轴在导出 PDF 时被截断
  // 同时调整 grid left 参数
  const option = {
    tooltip: { 
        trigger: 'axis',
        axisPointer: { type: 'cross' } 
    },
    legend: { bottom: 0 },
    grid: { 
        left: '0.25%', // 改为0%，让图表撑满容器，消除不对称留白
        right: '0.5%', 
        bottom: '10%', 
        top: '15%', 
        containLabel: true 
    },
    xAxis: { type: 'category', data: dates },
    yAxis: [
        { 
            type: 'value', 
             name: '净值',
             scale: true, 
             splitLine: { show: true, lineStyle: { type: 'dashed' } },
             axisLabel: { formatter: (val) => val.toFixed(3) }
         },
        {
            type: 'value',
            name: '规模(万元)',
            min: 0, 
            position: 'right',
            splitLine: { show: false }
        }
    ],
    series: series
  }
  
  myChart.setOption(option)
}

window.addEventListener('resize', () => {
  myChart && myChart.resize()
})
</script>

<template>
  <ElConfigProvider :locale="zhCn">
  <div class="container">
    <h1>产品收益报告生成器</h1>
    
    <div class="controls-card">
      <div class="control-row">
        <div class="control-item" style="flex: 1; min-width: 250px;">
          <span class="label-text">产品名称:</span>
          <el-select v-model="productName" placeholder="请选择产品" style="width: 100%">
            <el-option v-for="opt in productOptions" :key="opt.value" :label="opt.label" :value="opt.value" />
          </el-select>
        </div>

        <div class="control-item" style="flex: 1.2; min-width: 280px;">
          <span class="label-text">对比指数:</span>
          <el-select v-model="benchmark" placeholder="万得全A等权指数" style="width: 100%" clearable>
            <el-option v-for="opt in benchmarkOptions" :key="opt.value" :label="opt.label" :value="opt.value" />
          </el-select>
        </div>

        <div class="control-item" style="flex: 0 0 auto;">
          <span class="label-text">超额算法:</span>
            <el-radio-group v-model="excessMode">
            <el-radio-button label="div">除法</el-radio-button>
            <el-radio-button label="sub">做差</el-radio-button>
          </el-radio-group>
        </div>
      </div>

      <div class="control-row" style="margin-top: 20px;">
        <div class="control-item" style="flex: 0 0 auto;">
          <span class="label-text">时间设置:</span>
            <el-radio-group v-model="dateMode">
            <el-radio-button label="none">默认</el-radio-button>
            <el-radio-button label="start_date">运作起始日</el-radio-button>
            <el-radio-button label="date_range">时间范围</el-radio-button>
          </el-radio-group>
        </div>

        <div class="control-item date-placeholder">
            
           <div v-if="dateMode === 'start_date'" class="fade-in inner-date-group">
             <span class="label-text">起始日期:</span>
             <el-date-picker 
                v-model="customStartDate" 
                type="date" 
                placeholder="选择日期" 
                format="YYYY-MM-DD"
                value-format="YYYY-MM-DD"
                style="width: 160px" 
             />
           </div>
           
           <div v-if="dateMode === 'date_range'" class="fade-in inner-date-group">
             <span class="label-text">范围:</span>
             
             <el-date-picker
                v-model="rangeStart"
                type="date"
                placeholder="开始日期"
                format="YYYY-MM-DD"
                value-format="YYYY-MM-DD"
                style="width: 140px"
              />
              
              <span style="color: #909399; font-size: 14px;">至</span>
              
              <el-date-picker
                v-model="rangeEnd"
                type="date"
                placeholder="结束日期"
                format="YYYY-MM-DD"
                value-format="YYYY-MM-DD"
                style="width: 140px"
              />
           </div>
        </div>
      </div>

      <div class="action-row">
        <button 
          class="native-btn btn-primary" 
          @click="fetchReport" 
          :disabled="loading"
        >
          <svg v-if="!loading" viewBox="0 0 1024 1024" width="16" height="16" style="fill: currentColor; margin-right: 6px;">
            <path d="M512 64C264.6 64 64 264.6 64 512s200.6 448 448 448 448-200.6 448-448S759.4 64 512 64zm0 820c-205.4 0-372-166.6-372-372s166.6-372 372-372 372 166.6 372 372-166.6 372-372 372z"/>
            <path d="M623.6 316.7C593.6 290.4 554 276 512 276s-81.6 14.4-111.6 40.7C369.2 344 352 380.9 352 420v7.6c0 4.4 3.6 8 8 8h48c4.4 0 8-3.6 8-8V420c0-18.2 8-35.3 22.5-47.9 14-12.2 32.6-18.9 52.5-18.9s38.5 6.7 52.5 18.9C559.5 384.7 568 401.8 568 420v7.6c0 4.4 3.6 8 8 8h48c4.4 0 8-3.6 8-8V420c0-39.1-17.2-76-48.4-103.3z"/>
          </svg>
          <span>{{ loading ? '生成中...' : '生成报告' }}</span>
        </button>
        
        <button 
          class="native-btn btn-success" 
          @click="exportPDF" 
          :disabled="!reportData"
        >
          <svg viewBox="0 0 1024 1024" width="16" height="16" style="fill: currentColor; margin-right: 6px;">
            <path d="M505.7 661a8 8 0 0012.6 0l112-141.7c4.1-5.2.4-12.9-6.3-12.9h-74.1V168c0-4.4-3.6-8-8-8h-60c-4.4 0-8 3.6-8 8v338.3H400c-6.7 0-10.4 7.7-6.3 12.9l112 141.8zM878 626h-60c-4.4 0-8 3.6-8 8v154H214V634c0-4.4-3.6-8-8-8h-60c-4.4 0-8 3.6-8 8v198c0 17.7 14.3 32 32 32h684c17.7 0 32-14.3 32-32V634c0-4.4-3.6-8-8-8z"/>
          </svg>
          <span>导出PDF</span>
        </button>
      </div>
    </div>

    <div v-if="reportData && reportData.info" class="report-content">
      <div class="report-header-wrapper">
          <div class="header-row-1">
              <div class="header-logo">
                  <img :src="xmLogo" alt="Logo" style="height: 50px;" />
              </div>
              <div class="header-note">
                  （仅供产品持有人和代销机构参考）
              </div>
          </div>
          <div class="header-row-2">
              <div class="header-date">
                  {{ headerDate }}
              </div>
              <div class="header-separator">|</div>
              <div class="header-fund-name">
                  {{ reportData.info.fund_name }}净值周报
              </div>
          </div>
      </div>
      
      <transition name="el-zoom-in-top">
        <div class="section info-section" v-show="isInfoVisible">
          <div v-if="hiddenInfoRowIndices.size > 0 && !isExporting" class="hidden-tags-bar">
            <span class="tags-label">
                <el-icon style="vertical-align: middle"><View /></el-icon> 
                已隐藏行：
            </span>
            <div class="tags-wrapper">
                <el-tag 
                    v-for="item in hiddenInfoRowsList" 
                    :key="item.index" 
                    closable 
                    type="info"
                    effect="plain"
                    @close="toggleInfoRowVisibility(item.index)"
                    class="hidden-tag"
                >
                    {{ item.label }}
                </el-tag>
            </div>
            <el-button 
                type="primary" 
                link 
                size="small" 
                @click="restoreAllInfoRows"
                style="margin-left: 10px;"
            >
                <el-icon><RefreshLeft /></el-icon> 全部恢复
            </el-button>
          </div>

          <table class="info-table">
            <thead>
                <tr>
                    <th class="info-table-header" colspan="4">基本信息</th>
                    <th v-if="!isExporting" class="info-table-header" style="width: 60px;">操作</th>
                </tr>
            </thead>
            <tbody>
                <tr v-show="!hiddenInfoRowIndices.has(0)">
                    <td class="info-label">基金管理人</td>
                    <td class="info-value">{{ reportData.info.element_info?.fund_manager || '--' }}</td>
                    <td class="info-label">投资策略</td>
                    <td class="info-value">{{ reportData.info.element_info?.policy_name || '--' }}</td>
                    <td class="action-cell" v-if="!isExporting" @click="toggleInfoRowVisibility(0)" title="点击隐藏此行">
                        <span class="hide-icon">👁️‍🗨️</span>
                    </td>
                </tr>
                <tr v-show="!hiddenInfoRowIndices.has(1)">
                    <td class="info-label">基金托管人</td>
                    <td class="info-value">{{ reportData.info.element_info?.fund_custodian || '--' }}</td>
                    <td class="info-label">投资经理</td>
                    <td class="info-value">{{ reportData.info.element_info?.Investment_manager || '--' }}</td>
                    <td class="action-cell" v-if="!isExporting" @click="toggleInfoRowVisibility(1)" title="点击隐藏此行">
                        <span class="hide-icon">👁️‍🗨️</span>
                    </td>
                </tr>
                <tr v-show="!hiddenInfoRowIndices.has(2)">
                    <td class="info-label">销售机构</td>
                    <td class="info-value">{{ reportData.info.element_info?.sales_organization || '--' }}</td>
                    <td class="info-label">存续期限</td>
                    <td class="info-value">{{ reportData.info.element_info?.fund_duration || '--' }}</td>
                    <td class="action-cell" v-if="!isExporting" @click="toggleInfoRowVisibility(2)" title="点击隐藏此行">
                        <span class="hide-icon">👁️‍🗨️</span>
                    </td>
                </tr>
                <tr v-show="!hiddenInfoRowIndices.has(3)">
                    <td class="info-label">开放规则</td>
                    <td colspan="3" class="info-value" style="white-space: pre-wrap;">{{ reportData.info.element_info?.open_rules || '--' }}</td>
                    <td class="action-cell" v-if="!isExporting" @click="toggleInfoRowVisibility(3)" title="点击隐藏此行">
                        <span class="hide-icon">👁️‍🗨️</span>
                    </td>
                </tr>
                <tr v-show="!hiddenInfoRowIndices.has(4)">
                    <td class="info-label">成立时间</td>
                    <td class="info-value">{{ reportData.info.establishment_date_cn || '--' }}</td>
                    <td class="info-label">最新总规模</td>
                    <td class="info-value">
                        {{ reportData.info.latest_asset ? reportData.info.latest_asset.toLocaleString() : '--' }} 
                        <span v-if="reportData.info.latest_asset">（元）</span>
                    </td>
                    <td class="action-cell" v-if="!isExporting" @click="toggleInfoRowVisibility(4)" title="点击隐藏此行">
                        <span class="hide-icon">👁️‍🗨️</span>
                    </td>
                </tr>
                <tr v-show="!hiddenInfoRowIndices.has(5)">
                    <td class="info-label">最新单位净值</td>
                    <td class="info-value">{{ reportData.info.latest_net_value?.toFixed(4) || '--' }}</td>
                    <td class="info-label">最新累计净值</td>
                    <td class="info-value">
                        <div style="display: flex; justify-content: space-between;">
                            <span>{{ reportData.info.cum_net_value?.toFixed(4) || '--' }}</span>
                            <span style="color: #666; font-size: 13px;">{{ headerDate }}</span>
                        </div>
                    </td>
                    <td class="action-cell" v-if="!isExporting" @click="toggleInfoRowVisibility(5)" title="点击隐藏此行">
                        <span class="hide-icon">👁️‍🗨️</span>
                    </td>
                </tr>
            </tbody>
          </table>
        </div>
      </transition>

      <transition name="el-zoom-in-top">
        <div class="section chart-section" v-show="isChartVisible">
          <div class="chart-embedded-title">{{ chartTitle }}</div>
          <div ref="chartContainer" class="chart"></div>
        </div>
      </transition>

      <transition name="el-zoom-in-top">
        <div class="section table-section" v-show="isTableVisible">
          <div v-if="hiddenRowIndices.size > 0 && !isExporting" class="hidden-tags-bar">
          <span class="tags-label">
                <el-icon style="vertical-align: middle"><View /></el-icon> 
                已隐藏行：
            </span>
            
            <div class="tags-wrapper">
                <el-tag 
                    v-for="item in hiddenRowsList" 
                    :key="item.index" 
                    closable 
                    type="info"
                    effect="plain"
                    @close="toggleRowVisibility(item.index)"
                    class="hidden-tag"
                >
                    {{ item.label }}
                </el-tag>
            </div>
            
            <el-button 
                type="primary" 
                link 
                size="small" 
                @click="restoreAllRows"
                style="margin-left: 10px;"
            >
                <el-icon><RefreshLeft /></el-icon> 全部恢复
            </el-button>
          </div>
          <table>
            <thead>
              <tr>
                <th>统计指标</th>
                <th>运行期间</th>
                <th>产品收益</th>
                <template v-if="benchmark">
                  <th>同期{{ shortBenchmarkName }}收益</th>
                  <th>相对{{ shortBenchmarkName }}超额</th>
                </template>
                <template v-else>
                  <th>同期万得全A等权收益</th>
                </template>
                <th class="action-col" v-if="!isExporting">操作</th>
                </tr>
            </thead>
            <tbody>
              <tr v-for="(row, index) in reportData.summary" :key="index" v-show="!hiddenRowIndices.has(index)">
                <td>{{ row.metric }}</td>
                <td>{{ row.period }}</td>
                <td :class="{'positive': row.product_return && !row.product_return.startsWith('-'), 'negative': row.product_return && row.product_return.startsWith('-')}">
                  {{ row.product_return }}
                </td>
                
                <template v-if="benchmark">
                  <td>{{ row.benchmark_return }}</td>
                  <td>{{ row.excess_return }}</td>
                </template>
                <template v-else>
                  <td>{{ row.index_default_return }}</td>
                </template>
                <td class="action-cell" v-if="!isExporting" @click="toggleRowVisibility(index)" title="点击隐藏此行">
                  <span class="hide-icon">👁️‍🗨️</span>
                </td>
                </tr>
            </tbody>
          </table>
          
          <div class="remarks-section" v-if="reportData.remarks">
              <div class="comment1-box" v-if="reportData.remarks.comment1">
                  <span class="comment-content" v-html="formatContent(reportData.remarks.comment1, '备注')"></span>
              </div>
              <div class="comment2-box" v-if="reportData.remarks.comment2">
                  <div class="comment-content-red" v-html="formatContent(reportData.remarks.comment2, '免责声明')"></div>
              </div>
          </div>

        </div>
      </transition>
    </div>

    <div class="fab-container">
      <el-tooltip :content="isInfoVisible ? '隐藏基本信息' : '显示基本信息'" placement="left">
        <el-button 
          :type="isInfoVisible ? 'success' : 'info'" 
          circle 
          size="large" 
          class="modern-fab" 
          @click="isInfoVisible = !isInfoVisible"
        >
          <el-icon :size="20"><Tickets /></el-icon>
        </el-button>
      </el-tooltip>

      <el-tooltip :content="isChartVisible ? '隐藏净值走势' : '显示净值走势'" placement="left">
        <el-button 
          :type="isChartVisible ? 'warning' : 'info'" 
          circle 
          size="large" 
          class="modern-fab" 
          @click="isChartVisible = !isChartVisible"
        >
          <el-icon :size="20"><TrendCharts /></el-icon>
        </el-button>
      </el-tooltip>

      <el-tooltip :content="isTableVisible ? '隐藏统计数据' : '显示统计数据'" placement="left">
        <el-button 
          :type="isTableVisible ? 'primary' : 'info'" 
          circle 
          size="large" 
          class="modern-fab" 
          @click="isTableVisible = !isTableVisible"
        >
          <el-icon :size="20"><DataAnalysis /></el-icon>
        </el-button>
      </el-tooltip>
    </div>

  </div>
  </ElConfigProvider>
</template>

<style scoped>
.container {
  max-width: 1200px;
  margin: 0 auto;
  padding: 20px;
  font-family: Arial, sans-serif;
  padding-bottom: 80px; 
}

h1 { text-align: center; color: #333; margin-bottom: 30px; font-weight: bold; }

.controls-card {
  background: #fff;
  padding: 30px;
  border-radius: 8px;
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.1);
  margin-bottom: 30px;
}

.control-row {
  display: flex;
  align-items: center;
  gap: 30px;
  flex-wrap: wrap; 
}

.control-item {
  display: flex;
  align-items: center;
  gap: 10px;
}

.label-text {
  font-size: 14px;
  color: #606266;
  white-space: nowrap; 
  font-weight: 500;
}

.date-placeholder {
  min-width: 350px; 
  height: 32px;
  margin-left: auto;
  justify-content: flex-end;
}

.inner-date-group {
  display: flex;
  align-items: center;
  gap: 10px; 
}

.action-row {
  display: flex;
  justify-content: center;
  gap: 30px;
  margin-top: 30px;
  padding-top: 20px;
  border-top: 1px dashed #eee;
}

.native-btn {
  width: 130px;        
  height: 40px;        
  padding: 0;           
  border: none;         
  border-radius: 4px;   
  font-size: 14px;
  font-family: inherit;
  font-weight: 500;
  color: white;
  display: flex;
  justify-content: center; 
  align-items: center;     
  cursor: pointer;
  transition: all 0.2s ease;
  outline: none;
  box-shadow: 0 2px 4px rgba(0,0,0,0.1);
}

.native-btn:active {
  transform: translateY(1px);
  box-shadow: none;
}

.btn-primary {
  background-color: #409eff;
}
.btn-primary:hover {
  background-color: #66b1ff;
}
.btn-primary:disabled {
  background-color: #a0cfff;
  cursor: not-allowed;
}

.btn-success {
  background-color: #67c23a;
}
.btn-success:hover {
  background-color: #85ce61;
}
.btn-success:disabled {
  background-color: #b3e19d;
  cursor: not-allowed;
}

.fade-in {
    animation: fadeIn 0.5s ease;
}

@keyframes fadeIn {
    from { opacity: 0; transform: translateY(-5px); }
    to { opacity: 1; transform: translateY(0); }
}

.chart-embedded-title {
    font-size: 14px;
    font-weight: bold;
    color: #333;
    margin-bottom: -25px; 
    margin-left: 0; 
    padding-left: 10px; 
    position: relative;
    z-index: 10;
}

.section-header {
  position: relative; 
  display: flex;
  justify-content: center; 
  align-items: center;
  border-bottom: 2px solid #eee;
  padding-bottom: 10px;
  margin-bottom: 15px;
}

.section-header h2 {
  margin: 0;
}

.hidden-tags-bar {
    background-color: #f4f4f5;
    border: 1px dashed #dcdfe6;
    border-radius: 6px;
    padding: 10px 15px;
    margin-bottom: 15px;
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
    animation: fadeIn 0.3s ease;
}

.tags-label {
    font-size: 13px;
    color: #909399;
    margin-right: 5px;
    display: flex;
    align-items: center;
    gap: 4px;
}

.tags-wrapper {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
}

.hidden-tag {
    background-color: #fff !important;
    border-color: #e4e7ed !important;
    color: #909399 !important;
    transition: all 0.2s;
}

.hidden-tag:hover {
    color: #409eff !important;
    border-color: #c6e2ff !important;
    background-color: #ecf5ff !important;
}


.fab-container {
  position: fixed;
  bottom: 40px;
  right: 40px;
  display: flex;
  flex-direction: column;
  gap: 15px;
  z-index: 2000;
  align-items: center; 
}

.modern-fab {
  box-shadow: 0 6px 16px rgba(0, 0, 0, 0.15); 
  transition: all 0.3s cubic-bezier(0.25, 0.8, 0.25, 1);
  width: 50px !important;
  height: 50px !important;
  border: none !important;
  margin-left: 0 !important; 
}

.modern-fab:hover {
  transform: scale(1.1) translateY(-2px); 
  box-shadow: 0 8px 20px rgba(0, 0, 0, 0.25);
}

.el-button--info.modern-fab {
    opacity: 0.8;
    background-color: #909399;
}


.report-header-wrapper {
    margin-bottom: 20px;
}

.header-row-1 {
    display: flex;
    justify-content: space-between;
    align-items: flex-end; /* 底部对齐 */
    margin-bottom: 5px;
    padding: 0 5px; /* 微调以对齐 */
}

.header-logo {
    /* Logo 样式 */
}

.header-note {
    font-weight: bold;
    font-size: 14px;
    color: #333;
}

.header-row-2 {
    background-color: #c00000; /* 红色背景 */
    color: white;
    display: flex;
    justify-content: flex-start; /* 左对齐 */
    align-items: center;
    padding: 8px 15px;
    font-weight: bold;
    font-size: 16px;
    gap: 15px; /* 元素间距 */
}

.header-separator {
    color: white;
    font-weight: normal;
    opacity: 0.8;
}

.header-date {
    /* 日期样式 */
}

.remarks-section {
    margin-top: 20px;
    font-size: 14px;
    line-height: 1.6;
    text-align: left; /* 强制左对齐 */
}

.comment1-box {
    background-color: #fffbf0; 
    padding: 10px 15px;
    margin-bottom: 15px;
    color: #333;
    border-radius: 4px;
}

.comment2-box {
    background-color: #f4f6f8; 
    padding: 10px 15px;
    color: #333;
    border-radius: 4px;
}

.comment-content-red {
    text-align: justify;
}

.header-fund-name {
    /* 基金名称样式 */
}

.section { margin-bottom: 40px; }

.info-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 20px;
  background: #fff;
  padding: 20px;
  border: 1px solid #eee;
}

.info-item {
  display: flex;
  flex-direction: column;
}

.label { font-size: 12px; color: #888; margin-bottom: 4px; }
.value { font-size: 18px; font-weight: bold; color: #333; }

.info-table {
    width: 100%;
    border-collapse: collapse;
    margin-bottom: 20px;
    border: 1px solid #dcdfe6;
}

.info-table th, .info-table td {
    border: 1px solid #dcdfe6;
    padding: 10px 15px;
    font-size: 14px;
}

.info-table-header {
    background-color: #808080; /* 灰色背景 */
    color: white;
    text-align: center;
    font-weight: bold;
    font-size: 16px;
    padding: 10px;
}

.info-label {
    background-color: #e6e6e6; /* 浅灰背景 */
    width: 15%; /* 调整宽度比例 */
    font-weight: 500;
    color: #333;
}

.info-value {
    background-color: #fff;
    width: 35%;
    color: #333;
}

.chart {
  width: 100%;
  height: 400px;
}

table {
  width: 100%;
  border-collapse: collapse;
  margin-top: 10px;
}

th, td {
  padding: 12px;
  text-align: left;
  border-bottom: 1px solid #eee;
}

th { background-color: #f5f5f5; font-weight: 600; }

.positive { color: #f56c6c; } 
.negative { color: #67c23a; } 

.action-col {
  width: 60px;
  text-align: center;
}

.action-cell {
  text-align: center;
  cursor: pointer;
  color: #909399;
  transition: color 0.2s;
}

.action-cell:hover {
  color: #f56c6c;
  background-color: #fef0f0;
}

.hide-icon {
  font-size: 16px;
}
</style>