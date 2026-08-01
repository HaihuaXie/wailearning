<template>
  <div class="final-scores-page">
    <div class="page-header">
      <div>
        <el-button text class="back-button" @click="goBack">← 返回课程管理</el-button>
        <h1 class="page-title">录入最终成绩</h1>
        <p class="page-subtitle">
          {{ courseInfo ? `${courseInfo.subject_name} · ${courseInfo.class_name || '未分配班级'} · ${courseInfo.semester}` : '正在读取课程信息…' }}
        </p>
      </div>
      <div class="header-actions">
        <el-button :disabled="!scoreRows.length" @click="downloadTemplate">下载成绩模板</el-button>
        <el-upload
          accept=".csv,.xls,.xlsx"
          :auto-upload="false"
          :show-file-list="false"
          :on-change="handleImportFile"
        >
          <el-button :disabled="!scoreRows.length">导入成绩</el-button>
        </el-upload>
        <el-button type="primary" :loading="saving" :disabled="!scoreRows.length" @click="saveScores">
          保存成绩
        </el-button>
      </div>
    </div>

    <el-alert
      title="支持 CSV、XLS、XLSX 文件。请使用“下载成绩模板”生成的学号、姓名、最终成绩三列；最终成绩范围为 0–100。"
      type="info"
      :closable="false"
      class="import-tip"
    />

    <el-card v-loading="loading" shadow="never">
      <template #header>
        <div class="table-toolbar">
          <div class="score-summary">
            <span>学生 {{ scoreRows.length }} 人</span>
            <span>已录入 {{ enteredCount }} 人</span>
            <span>平均分 {{ averageScore }}</span>
          </div>
          <el-input
            v-model="keyword"
            clearable
            placeholder="按姓名或学号搜索"
            class="search-input"
          />
        </div>
      </template>

      <el-empty v-if="!loading && !scoreRows.length" description="该课程暂时没有学生" />

      <el-table v-else :data="filteredRows" row-key="student_id">
        <el-table-column type="index" label="#" width="70" />
        <el-table-column prop="student_name" label="学生姓名" min-width="180" />
        <el-table-column prop="student_no" label="学号" min-width="180" />
        <el-table-column label="最终成绩" min-width="220">
          <template #default="{ row }">
            <el-input-number
              v-model="row.score"
              :min="0"
              :max="100"
              :precision="2"
              :step="0.5"
              controls-position="right"
              placeholder="请输入 0–100"
            />
          </template>
        </el-table-column>
        <el-table-column label="状态" width="120">
          <template #default="{ row }">
            <el-tag v-if="hasScore(row.score)" :type="scoreTag(row.score)">
              {{ Number(row.score) >= 60 ? '已录入' : '未及格' }}
            </el-tag>
            <el-tag v-else type="info">未录入</el-tag>
          </template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { useRoute, useRouter } from 'vue-router'
import * as XLSX from 'xlsx'

import api from '@/api'

const route = useRoute()
const router = useRouter()

const loading = ref(false)
const saving = ref(false)
const keyword = ref('')
const courseInfo = ref(null)
const scoreRows = ref([])

const hasScore = value => value !== null && value !== undefined && `${value}`.trim() !== ''

const enteredCount = computed(() => scoreRows.value.filter(item => hasScore(item.score)).length)
const averageScore = computed(() => {
  const values = scoreRows.value.filter(item => hasScore(item.score)).map(item => Number(item.score))
  if (!values.length) return '--'
  return (values.reduce((sum, value) => sum + value, 0) / values.length).toFixed(1)
})

const filteredRows = computed(() => {
  const search = keyword.value.trim().toLowerCase()
  if (!search) return scoreRows.value
  return scoreRows.value.filter(item =>
    `${item.student_name || ''}`.toLowerCase().includes(search)
    || `${item.student_no || ''}`.toLowerCase().includes(search)
  )
})

const loadFinalScores = async () => {
  loading.value = true
  try {
    const result = await api.scores.getFinalScores(route.params.id)
    courseInfo.value = result
    scoreRows.value = (result.students || []).map(item => ({
      ...item,
      score: hasScore(item.score) ? Number(item.score) : null
    }))
  } finally {
    loading.value = false
  }
}

const goBack = () => router.push('/subjects')

const scoreTag = score => {
  const value = Number(score)
  if (value >= 90) return 'success'
  if (value >= 60) return 'warning'
  return 'danger'
}

const validateScores = () => {
  const invalidRow = scoreRows.value.find(item => {
    if (!hasScore(item.score)) return false
    const value = Number(item.score)
    return Number.isNaN(value) || value < 0 || value > 100
  })

  if (invalidRow) {
    ElMessage.error(`${invalidRow.student_name} 的成绩无效，请输入 0 到 100 之间的数字`)
    return false
  }
  return true
}

const saveScores = async () => {
  if (!validateScores()) return

  saving.value = true
  try {
    const result = await api.scores.updateFinalScores(route.params.id, {
      scores: scoreRows.value.map(item => ({
        student_id: item.student_id,
        score: hasScore(item.score) ? Number(item.score) : null
      }))
    })
    courseInfo.value = result
    scoreRows.value = (result.students || []).map(item => ({
      ...item,
      score: hasScore(item.score) ? Number(item.score) : null
    }))
    ElMessage.success('最终成绩已保存')
  } finally {
    saving.value = false
  }
}

const safeFileName = value => `${value || '课程'}`.replace(/[\\/:*?"<>|]/g, '_')

const downloadTemplate = () => {
  const rows = scoreRows.value.map(item => ({
    学号: item.student_no || '',
    姓名: item.student_name,
    最终成绩: hasScore(item.score) ? Number(item.score) : ''
  }))
  const worksheet = XLSX.utils.json_to_sheet(rows, { header: ['学号', '姓名', '最终成绩'] })
  worksheet['!cols'] = [{ wch: 20 }, { wch: 18 }, { wch: 14 }]
  const workbook = XLSX.utils.book_new()
  XLSX.utils.book_append_sheet(workbook, worksheet, '最终成绩')
  XLSX.writeFile(workbook, `${safeFileName(courseInfo.value?.subject_name)}_最终成绩导入模板.xlsx`)
}

const pickCell = (row, keys) => {
  for (const key of keys) {
    if (Object.prototype.hasOwnProperty.call(row, key)) return row[key]
  }
  return undefined
}

const handleImportFile = async uploadFile => {
  const file = uploadFile?.raw
  if (!file) return

  try {
    const workbook = XLSX.read(await file.arrayBuffer(), { type: 'array' })
    const worksheet = workbook.Sheets[workbook.SheetNames[0]]
    const importedRows = XLSX.utils.sheet_to_json(worksheet, { defval: '' })
    if (!importedRows.length) {
      ElMessage.warning('导入文件中没有成绩数据')
      return
    }

    const studentByNo = new Map(scoreRows.value.map(item => [`${item.student_no || ''}`.trim(), item]))
    const seenStudentNos = new Set()
    const errors = []
    const pendingUpdates = []

    importedRows.forEach((row, index) => {
      const rowNumber = index + 2
      const studentNo = `${pickCell(row, ['学号', 'student_no', 'Student No']) ?? ''}`.trim()
      const rawScore = pickCell(row, ['最终成绩', '成绩', 'score', 'Score'])

      if (!studentNo) {
        errors.push(`第 ${rowNumber} 行缺少学号`)
        return
      }
      if (seenStudentNos.has(studentNo)) {
        errors.push(`第 ${rowNumber} 行学号 ${studentNo} 重复`)
        return
      }
      seenStudentNos.add(studentNo)

      const target = studentByNo.get(studentNo)
      if (!target) {
        errors.push(`第 ${rowNumber} 行学号 ${studentNo} 不在该课程名单中`)
        return
      }
      if (rawScore === '' || rawScore === null || rawScore === undefined) {
        return
      }

      const score = Number(rawScore)
      if (Number.isNaN(score) || score < 0 || score > 100) {
        errors.push(`第 ${rowNumber} 行成绩必须在 0 到 100 之间`)
        return
      }

      pendingUpdates.push({ target, score })
    })

    if (errors.length) {
      const preview = errors.slice(0, 4).join('；')
      ElMessage.error(`${preview}${errors.length > 4 ? `；另有 ${errors.length - 4} 项错误` : ''}`)
      return
    }

    pendingUpdates.forEach(({ target, score }) => {
      target.score = score
    })
    ElMessage.success(`已导入 ${pendingUpdates.length} 名学生的成绩，请确认后点击“保存成绩”`)
  } catch (error) {
    console.error('导入成绩失败', error)
    ElMessage.error('无法读取该文件，请使用下载的模板重新导入')
  }
}

onMounted(loadFinalScores)
</script>

<style scoped>
.final-scores-page {
  padding: 24px;
}

.page-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 20px;
  margin-bottom: 20px;
}

.back-button {
  margin: 0 0 8px -12px;
}

.page-title {
  margin: 0 0 8px;
  color: #0f172a;
  font-size: 28px;
}

.page-subtitle {
  margin: 0;
  color: #64748b;
}

.header-actions,
.score-summary,
.table-toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
}

.header-actions {
  flex-wrap: wrap;
  justify-content: flex-end;
}

.import-tip {
  margin-bottom: 20px;
}

.table-toolbar {
  justify-content: space-between;
}

.score-summary {
  flex-wrap: wrap;
  color: #475569;
}

.score-summary span + span::before {
  margin-right: 12px;
  color: #cbd5e1;
  content: '·';
}

.search-input {
  width: 260px;
}

@media (max-width: 900px) {
  .page-header,
  .table-toolbar {
    flex-direction: column;
    align-items: stretch;
  }

  .header-actions {
    justify-content: flex-start;
  }

  .search-input {
    width: 100%;
  }
}
</style>
