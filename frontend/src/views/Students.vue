<template>
  <div class="students-page">
    <div class="page-header">
      <div>
        <h1 class="page-title">{{ pageTitle }}</h1>
        <p class="page-subtitle">{{ pageSubtitle }}</p>
      </div>
    </div>

    <el-empty
      v-if="showEmpty"
      :description="emptyText"
    />

    <template v-else>
      <el-alert
        v-if="showTeacherAlert"
        title="当前课程学生名单支持手动移除选课学生。"
        type="warning"
        :closable="false"
        class="info-alert"
      />

      <el-card shadow="never">
        <template #header>
          <div class="card-header-block">
            <div class="card-header">
              <div>
                <strong>{{ cardTitle }}</strong>
                <span class="header-count">共 {{ students.length }} 人</span>
              </div>

              <div v-if="isAdminView" class="card-actions">
                <el-button type="primary" @click="router.push('/students/new')">新增学生</el-button>
                <div class="import-action-group">
                  <el-button type="primary" :loading="importing" @click="triggerImport">
                    一键导入名单
                  </el-button>
                  <div class="template-links" aria-label="学生名单模板下载">
                    <span>模板：</span>
                    <el-link type="primary" :underline="false" @click="downloadTemplate('xlsx')">Excel</el-link>
                    <span class="template-separator">|</span>
                    <el-link type="primary" :underline="false" @click="downloadTemplate('csv')">CSV</el-link>
                  </div>
                </div>
                <el-button type="success" :loading="exporting" @click="openExportDialog">
                  一键导出成绩
                </el-button>
                <input
                  ref="fileInputRef"
                  class="hidden-file-input"
                  type="file"
                  accept=".xlsx,.xls,.csv"
                  @change="handleFileChange"
                />
              </div>
            </div>

            <p v-if="isAdminView" class="import-tip">
              支持 Excel / CSV 文件，模板列为：姓名、性别、学号、所属班级。导入时若发现新班级，会自动在系统中创建。
            </p>
          </div>
        </template>

        <el-table :data="students" v-loading="loading || importing">
          <template v-if="isAdminView">
            <el-table-column prop="name" label="姓名" min-width="160" />
            <el-table-column label="性别" width="120">
              <template #default="{ row }">
                {{ genderText(row.gender) }}
              </template>
            </el-table-column>
            <el-table-column prop="student_no" label="学号" min-width="180" />
            <el-table-column label="所属班级" min-width="180">
              <template #default="{ row }">
                {{ row.class_name || '未分配班级' }}
              </template>
            </el-table-column>
            <el-table-column label="账号状态" width="120">
              <template #default="{ row }">
                <el-tag :type="row.has_user ? 'success' : 'info'">
                  {{ row.has_user ? '已生成' : '未生成' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="成绩与绩点" width="150" align="center">
              <template #default="{ row }">
                <el-button
                  v-if="row.gpa !== null && row.gpa !== undefined"
                  link
                  type="primary"
                  class="gpa-link"
                  @click="openAcademicRecord(row)"
                >
                  {{ Number(row.gpa).toFixed(2) }}
                </el-button>
                <el-button v-else link type="info" class="gpa-link" @click="openAcademicRecord(row)">
                  暂无成绩
                </el-button>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="180" fixed="right">
              <template #default="{ row }">
                <el-button type="primary" size="small" @click="router.push(`/students/${row.id}/edit`)">
                  编辑
                </el-button>
                <el-button type="danger" size="small" @click="deleteStudent(row)">
                  删除
                </el-button>
              </template>
            </el-table-column>
          </template>

          <template v-else-if="isClassTeacherView">
            <el-table-column prop="name" label="姓名" min-width="140" />
            <el-table-column label="性别" width="100">
              <template #default="{ row }">
                {{ genderText(row.gender) }}
              </template>
            </el-table-column>
            <el-table-column prop="student_no" label="学号" min-width="160" />
            <el-table-column prop="class_name" label="班级" min-width="160" />
            <el-table-column prop="phone" label="联系电话" min-width="150" />
            <el-table-column prop="parent_phone" label="家长电话" min-width="150" />
            <el-table-column prop="address" label="家庭住址" min-width="220" show-overflow-tooltip />
          </template>

          <template v-else>
            <el-table-column prop="student_name" label="学生姓名" min-width="160" />
            <el-table-column prop="student_no" label="学号" width="160" />
            <el-table-column prop="class_name" label="所属班级" width="180" />
            <el-table-column label="选课方式" width="120">
              <template #default="{ row }">
                <el-select
                  v-if="canManageRoster"
                  :model-value="row.enrollment_type || 'required'"
                  size="small"
                  style="width: 100%"
                  @change="value => updateEnrollmentType(row, value)"
                >
                  <el-option label="必修" value="required" />
                  <el-option label="选修" value="elective" />
                </el-select>
                <el-tag v-else :type="(row.enrollment_type || 'required') === 'elective' ? 'warning' : 'success'">
                  {{ (row.enrollment_type || 'required') === 'elective' ? '选修' : '必修' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column v-if="canManageRoster" label="操作" width="140">
              <template #default="{ row }">
                <el-button type="danger" size="small" @click="removeStudent(row)">
                  移除
                </el-button>
              </template>
            </el-table-column>
          </template>
        </el-table>
      </el-card>
    </template>

    <el-dialog
      v-model="exportDialogVisible"
      title="选择需要导出成绩的学生"
      width="760px"
      destroy-on-close
    >
      <div class="export-toolbar">
        <el-input
          v-model="exportSearchKeyword"
          clearable
          placeholder="搜索姓名、学号或班级"
          class="export-search"
        />
        <div class="export-selection-actions">
          <el-button size="small" @click="selectAllExportStudents">全选全部</el-button>
          <el-button size="small" @click="clearExportSelection">清空选择</el-button>
        </div>
      </div>

      <el-table
        ref="exportTableRef"
        :data="filteredExportStudents"
        row-key="id"
        max-height="430"
        empty-text="没有匹配的学生"
        @selection-change="handleExportSelectionChange"
      >
        <el-table-column type="selection" width="55" :reserve-selection="true" />
        <el-table-column prop="name" label="姓名" min-width="150" />
        <el-table-column prop="student_no" label="学号" min-width="170" />
        <el-table-column label="班级" min-width="170">
          <template #default="{ row }">{{ row.class_name || '未分配班级' }}</template>
        </el-table-column>
        <el-table-column label="绩点" width="100" align="center">
          <template #default="{ row }">{{ formatGpa(row.gpa) }}</template>
        </el-table-column>
      </el-table>

      <p class="export-tip">
        导出的 Excel 包含“学生绩点汇总”和“各科成绩明细”两个工作表。
      </p>

      <template #footer>
        <div class="export-dialog-footer">
          <span>已选择 {{ exportSelectedStudents.length }} / {{ students.length }} 人</span>
          <div>
            <el-button @click="exportDialogVisible = false">取消</el-button>
            <el-button
              type="success"
              :loading="exporting"
              :disabled="!exportSelectedStudents.length"
              @click="exportSelectedScores"
            >
              导出 Excel
            </el-button>
          </div>
        </div>
      </template>
    </el-dialog>

    <el-dialog
      v-model="academicRecordVisible"
      :title="academicRecordTitle"
      width="720px"
      destroy-on-close
    >
      <div v-loading="academicRecordLoading" class="academic-record">
        <div v-if="academicRecord" class="academic-summary">
          <div>
            <span class="summary-label">平均绩点</span>
            <strong class="summary-gpa">{{ formatGpa(academicRecord.gpa) }}</strong>
          </div>
          <div>
            <span class="summary-label">已录入课程</span>
            <strong>{{ academicRecord.course_count }} 门</strong>
          </div>
          <div>
            <span class="summary-label">学号</span>
            <strong>{{ academicRecord.student_no || '-' }}</strong>
          </div>
          <div>
            <span class="summary-label">班级</span>
            <strong>{{ academicRecord.class_name || '未分配班级' }}</strong>
          </div>
        </div>

        <el-table
          v-if="academicRecord"
          :data="academicRecord.courses"
          empty-text="暂无课程最终成绩"
          max-height="420"
        >
          <el-table-column prop="subject_name" label="课程" min-width="180" />
          <el-table-column prop="semester" label="学期" min-width="160" />
          <el-table-column label="最终成绩" width="120" align="center">
            <template #default="{ row }">{{ formatScore(row.final_score) }}</template>
          </el-table-column>
          <el-table-column label="单科绩点" width="120" align="center">
            <template #default="{ row }">
              <el-tag :type="gradePointTag(row.grade_point)">{{ Number(row.grade_point).toFixed(1) }}</el-tag>
            </template>
          </el-table-column>
        </el-table>

        <p v-if="academicRecord" class="gpa-rule-tip">
          平均绩点按已录入的各科最终成绩等权计算，采用 4.0 分段制；未录入最终成绩的课程不参与计算。
        </p>
      </div>
      <template #footer>
        <el-button @click="academicRecordVisible = false">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import * as XLSX from 'xlsx'

import api from '@/api'
import { useUserStore } from '@/stores/user'
import { resolveClassTeacherClassId, resolveClassTeacherClassName } from '@/utils/classTeacher'

const router = useRouter()
const userStore = useUserStore()

const TEMPLATE_HEADERS = ['姓名', '性别', '学号', '所属班级']
const TEMPLATE_ROWS = [
  {
    姓名: '张三',
    性别: '男',
    学号: '2026001',
    所属班级: '高一(1)班'
  }
]

const loading = ref(false)
const importing = ref(false)
const students = ref([])
const fileInputRef = ref(null)
const classTeacherCourses = ref([])
const academicRecordVisible = ref(false)
const academicRecordLoading = ref(false)
const academicRecord = ref(null)
const academicRecordStudent = ref(null)
const exportDialogVisible = ref(false)
const exporting = ref(false)
const exportSearchKeyword = ref('')
const exportSelectedStudents = ref([])
const exportTableRef = ref(null)

const selectedCourse = computed(() => userStore.selectedCourse)
const isAdminView = computed(() => userStore.isAdmin)
const isClassTeacherView = computed(() => userStore.isClassTeacher)
const canManageRoster = computed(() => userStore.canManageTeaching && !isAdminView.value && !isClassTeacherView.value)
const currentClassId = computed(() => resolveClassTeacherClassId(userStore.userInfo, classTeacherCourses.value))
const currentClassName = computed(() => resolveClassTeacherClassName(userStore.userInfo, classTeacherCourses.value) || '未分配班级')

const pageTitle = computed(() => {
  if (isClassTeacherView.value) {
    return '学生信息'
  }

  return isAdminView.value ? '学生管理' : '学生信息'
})

const pageSubtitle = computed(() => {
  if (isAdminView.value) {
    return '查看全校学生名单，并支持新增、编辑、删除和批量导入。'
  }

  if (isClassTeacherView.value) {
    return currentClassId.value ? `${currentClassName.value} 全部学生信息` : '请先为班主任账号分配班级。'
  }

  if (selectedCourse.value) {
    return `${selectedCourse.value.name} · ${selectedCourse.value.class_name || '未分配班级'}`
  }

  return '请先选择一门课程查看课程学生名单。'
})

const showEmpty = computed(() => {
  if (isAdminView.value) {
    return false
  }

  if (isClassTeacherView.value) {
    return !currentClassId.value
  }

  return !selectedCourse.value
})

const emptyText = computed(() => (isClassTeacherView.value ? '当前班主任账号没有绑定班级。' : '请先选择一门课程。'))
const showTeacherAlert = computed(() => !isAdminView.value && !isClassTeacherView.value && Boolean(selectedCourse.value))

const cardTitle = computed(() => {
  if (isAdminView.value) {
    return '全校学生名单'
  }

  if (isClassTeacherView.value) {
    return `${currentClassName.value} 学生名单`
  }

  return '课程学生名单'
})

const academicRecordTitle = computed(() =>
  academicRecordStudent.value ? `${academicRecordStudent.value.name} · 各科成绩` : '各科成绩'
)

const filteredExportStudents = computed(() => {
  const keyword = exportSearchKeyword.value.trim().toLowerCase()
  if (!keyword) return students.value

  return students.value.filter(student =>
    [student.name, student.student_no, student.class_name]
      .some(value => String(value || '').toLowerCase().includes(keyword))
  )
})

const formatGpa = value => (value === null || value === undefined ? '--' : Number(value).toFixed(2))
const formatScore = value => (Number.isInteger(Number(value)) ? Number(value).toFixed(0) : Number(value).toFixed(1))
const gradePointTag = value => {
  if (Number(value) >= 3.7) return 'success'
  if (Number(value) >= 2.0) return 'primary'
  if (Number(value) >= 1.0) return 'warning'
  return 'danger'
}

const openAcademicRecord = async student => {
  academicRecordStudent.value = student
  academicRecord.value = null
  academicRecordVisible.value = true
  academicRecordLoading.value = true

  try {
    academicRecord.value = await api.students.getAcademicRecord(student.id)
  } catch (error) {
    console.error('加载学生成绩明细失败', error)
    academicRecordVisible.value = false
  } finally {
    academicRecordLoading.value = false
  }
}

const handleExportSelectionChange = selection => {
  exportSelectedStudents.value = selection
}

const clearExportSelection = () => {
  exportTableRef.value?.clearSelection()
}

const selectAllExportStudents = async () => {
  exportTableRef.value?.clearSelection()
  await nextTick()
  students.value.forEach(student => exportTableRef.value?.toggleRowSelection(student, true))
}

const openExportDialog = async () => {
  if (!students.value.length) {
    ElMessage.warning('当前没有可导出的学生')
    return
  }

  exportSearchKeyword.value = ''
  exportSelectedStudents.value = []
  exportDialogVisible.value = true
  await nextTick()
  await selectAllExportStudents()
}

const setExportColumnWidths = worksheet => {
  worksheet['!cols'] = [
    { wch: 16 },
    { wch: 18 },
    { wch: 20 },
    { wch: 14 },
    { wch: 14 },
    { wch: 18 },
    { wch: 14 }
  ]
}

const exportSelectedScores = async () => {
  const selected = exportSelectedStudents.value
  if (!selected.length) {
    ElMessage.warning('请至少选择一名学生')
    return
  }

  exporting.value = true
  try {
    const records = await api.students.getAcademicRecords(selected.map(student => student.id))
    const summaryRows = records.map(record => ({
      姓名: record.student_name,
      学号: record.student_no || '',
      班级: record.class_name || '未分配班级',
      平均绩点: record.gpa === null || record.gpa === undefined ? '' : Number(record.gpa).toFixed(2),
      已录入课程数: record.course_count
    }))
    const detailRows = records.flatMap(record => {
      if (!record.courses.length) {
        return [{
          姓名: record.student_name,
          学号: record.student_no || '',
          班级: record.class_name || '未分配班级',
          课程: '',
          学期: '',
          最终成绩: '',
          单科绩点: ''
        }]
      }

      return record.courses.map(course => ({
        姓名: record.student_name,
        学号: record.student_no || '',
        班级: record.class_name || '未分配班级',
        课程: course.subject_name,
        学期: course.semester,
        最终成绩: course.final_score,
        单科绩点: Number(course.grade_point).toFixed(1)
      }))
    })

    const workbook = XLSX.utils.book_new()
    const summarySheet = XLSX.utils.json_to_sheet(summaryRows)
    const detailSheet = XLSX.utils.json_to_sheet(detailRows)
    setExportColumnWidths(summarySheet)
    setExportColumnWidths(detailSheet)
    XLSX.utils.book_append_sheet(workbook, summarySheet, '学生绩点汇总')
    XLSX.utils.book_append_sheet(workbook, detailSheet, '各科成绩明细')

    const dateText = new Date().toISOString().slice(0, 10)
    XLSX.writeFile(workbook, `学生成绩_${dateText}.xlsx`)
    ElMessage.success(`已导出 ${records.length} 名学生的成绩`)
    exportDialogVisible.value = false
  } catch (error) {
    console.error('导出学生成绩失败', error)
  } finally {
    exporting.value = false
  }
}

const genderText = gender => {
  if (gender === 'male') {
    return '男'
  }
  if (gender === 'female') {
    return '女'
  }
  return '-'
}

const normalizeCellValue = value => {
  if (value === undefined || value === null) {
    return ''
  }
  return String(value).trim()
}

const normalizeRowKeys = row =>
  Object.fromEntries(
    Object.entries(row).map(([key, value]) => [
      String(key).replace(/^\uFEFF/, '').trim(),
      value
    ])
  )

const normalizeGenderInput = value => {
  const gender = normalizeCellValue(value).replace(/\s+/g, '').toLowerCase()
  const genderMap = {
    男: 'male',
    male: 'male',
    m: 'male',
    '1': 'male',
    女: 'female',
    female: 'female',
    f: 'female',
    '0': 'female'
  }
  return genderMap[gender] || ''
}

const resetFileInput = () => {
  if (fileInputRef.value) {
    fileInputRef.value.value = ''
  }
}

const triggerImport = () => {
  fileInputRef.value?.click()
}

const downloadBlob = (blob, filename) => {
  const url = window.URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  window.URL.revokeObjectURL(url)
}

const downloadTemplate = format => {
  const worksheet = XLSX.utils.json_to_sheet(TEMPLATE_ROWS, { header: TEMPLATE_HEADERS })

  if (format === 'csv') {
    const csv = XLSX.utils.sheet_to_csv(worksheet)
    downloadBlob(new Blob(['\uFEFF', csv], { type: 'text/csv;charset=utf-8;' }), '学生导入模板.csv')
    return
  }

  const workbook = XLSX.utils.book_new()
  XLSX.utils.book_append_sheet(workbook, worksheet, '学生名单')
  XLSX.writeFile(workbook, '学生导入模板.xlsx')
}

const readWorkbook = async file => {
  const buffer = await file.arrayBuffer()
  const lowerName = file.name.toLowerCase()

  if (lowerName.endsWith('.csv')) {
    let content = new TextDecoder('utf-8').decode(buffer)

    if (content.includes('\uFFFD')) {
      try {
        content = new TextDecoder('gbk').decode(buffer)
      } catch (error) {
        console.warn('CSV GBK decode failed, fallback to UTF-8', error)
      }
    }

    return XLSX.read(content, { type: 'string' })
  }

  return XLSX.read(buffer, { type: 'array' })
}

const parseImportRows = rows => {
  const errors = []
  const payload = []

  rows.forEach((rawRow, index) => {
    const rowNumber = index + 2
    const row = normalizeRowKeys(rawRow)
    const name = normalizeCellValue(row.姓名 || row.学生姓名 || row.name)
    const gender = normalizeGenderInput(row.性别 || row.gender)
    const studentNo = normalizeCellValue(row.学号 || row.student_no || row.studentNo)
    const className = normalizeCellValue(row.所属班级 || row.班级 || row.class_name)

    const isEmptyRow = [name, studentNo, className, normalizeCellValue(row.性别 || row.gender)].every(
      value => !value
    )
    if (isEmptyRow) {
      return
    }

    if (!name) {
      errors.push(`第 ${rowNumber} 行缺少“姓名”`)
      return
    }

    if (!gender) {
      errors.push(`第 ${rowNumber} 行“性别”仅支持 男/女`)
      return
    }

    if (!studentNo) {
      errors.push(`第 ${rowNumber} 行缺少“学号”`)
      return
    }

    if (!className) {
      errors.push(`第 ${rowNumber} 行缺少“所属班级”`)
      return
    }

    payload.push({
      name,
      gender,
      student_no: studentNo,
      class_name: className
    })
  })

  return { errors, payload }
}

const loadAllStudents = async () => {
  const allStudents = []
  const pageSize = 1000
  let page = 1
  let total = 0

  do {
    const result = await api.students.list({ page, page_size: pageSize })
    const pageData = result?.data || []
    total = result?.total || pageData.length
    allStudents.push(...pageData)

    if (pageData.length < pageSize) {
      break
    }

    page += 1
  } while (allStudents.length < total)

  return allStudents
}

const ensureClassTeacherCourses = async () => {
  if (!isClassTeacherView.value) {
    return
  }

  classTeacherCourses.value = await userStore.fetchTeachingCourses(true)
}

const loadStudents = async () => {
  loading.value = true

  try {
    if (isAdminView.value) {
      students.value = await loadAllStudents()
      return
    }

    if (isClassTeacherView.value) {
      await ensureClassTeacherCourses()

      if (!currentClassId.value) {
        students.value = []
        return
      }

      const result = await api.students.list({
        class_id: currentClassId.value,
        page: 1,
        page_size: 1000
      })
      students.value = result?.data || []
      return
    }

    if (!selectedCourse.value) {
      students.value = []
      return
    }

    students.value = await api.courses.getStudents(selectedCourse.value.id)
  } catch (error) {
    console.error('加载学生数据失败', error)
    ElMessage.error('加载学生数据失败')
  } finally {
    loading.value = false
  }
}

const handleFileChange = async event => {
  const file = event.target.files?.[0]
  if (!file) {
    return
  }

  importing.value = true

  try {
    const workbook = await readWorkbook(file)
    const sheetName = workbook.SheetNames?.[0]
    if (!sheetName) {
      ElMessage.error('导入文件为空，请检查后重试')
      return
    }

    const worksheet = workbook.Sheets[sheetName]
    const matrix = XLSX.utils.sheet_to_json(worksheet, { header: 1, defval: '', raw: false })
    const headers = (matrix[0] || []).map(cell => normalizeCellValue(cell).replace(/^\uFEFF/, ''))
    const missingHeaders = TEMPLATE_HEADERS.filter(header => !headers.includes(header))

    if (missingHeaders.length > 0) {
      ElMessage.error(`缺少模板列：${missingHeaders.join('、')}`)
      return
    }

    const rows = XLSX.utils.sheet_to_json(worksheet, { defval: '', raw: false })
    const { errors, payload } = parseImportRows(rows)

    if (errors.length > 0) {
      await ElMessageBox.alert(errors.slice(0, 10).join('\n'), '文件校验未通过', {
        confirmButtonText: '知道了'
      })
      return
    }

    if (!payload.length) {
      ElMessage.warning('文件中没有可导入的数据')
      return
    }

    const result = await api.students.batchCreate({ students: payload })
    const createdClasses = result?.created_classes || []
    const successCount = result?.success || 0
    const failedCount = result?.failed || 0

    if (successCount > 0) {
      const successParts = [`成功导入 ${successCount} 名学生`]
      if (createdClasses.length > 0) {
        successParts.push(`自动创建 ${createdClasses.length} 个班级`)
      }
      if (failedCount > 0) {
        successParts.push(`失败 ${failedCount} 条`)
      }
      ElMessage({
        type: failedCount > 0 ? 'warning' : 'success',
        message: successParts.join('，'),
        duration: 5000
      })
    }

    if (failedCount > 0) {
      const detailLines = [
        `成功：${successCount} 人`,
        `失败：${failedCount} 条`
      ]

      if (createdClasses.length > 0) {
        detailLines.push(`自动创建班级：${createdClasses.join('、')}`)
      }

      const errorLines = (result?.errors || []).slice(0, 10)
      if (errorLines.length > 0) {
        detailLines.push('')
        detailLines.push('失败明细：')
        detailLines.push(...errorLines)
      }

      await ElMessageBox.alert(detailLines.join('\n'), '导入结果', {
        confirmButtonText: '知道了'
      })
    }

    await loadStudents()
  } catch (error) {
    console.error('导入学生名单失败', error)
  } finally {
    importing.value = false
    resetFileInput()
  }
}

const deleteStudent = async student => {
  try {
    await ElMessageBox.confirm(
      `确认删除学生“${student.name}”吗？删除后会同步移除该学生的关联成绩、考勤和课程关联数据。`,
      '确认删除学生',
      {
        type: 'warning',
        confirmButtonText: '确认删除',
        cancelButtonText: '取消',
        confirmButtonClass: 'el-button--danger',
        distinguishCancelAndClose: true,
        closeOnClickModal: false,
        closeOnPressEscape: false
      }
    )
    await api.students.delete(student.id)
    ElMessage.success('学生已删除')
    await loadStudents()
  } catch (error) {
    if (error !== 'cancel' && error !== 'close') {
      console.error('删除学生失败', error)
    }
  }
}

const removeStudent = async row => {
  try {
    await ElMessageBox.confirm(
      `确认将 ${row.student_name} 从 ${selectedCourse.value.name} 中移除吗？`,
      '移除学生',
      { type: 'warning' }
    )
    await api.courses.removeStudent(selectedCourse.value.id, row.student_id)
    ElMessage.success('学生已从课程中移除')
    await loadStudents()
  } catch (error) {
    if (error !== 'cancel') {
      console.error('移除学生失败', error)
    }
  }
}

const updateEnrollmentType = async (row, value) => {
  if (!selectedCourse.value) {
    return
  }

  try {
    const updated = await api.courses.updateEnrollmentType(selectedCourse.value.id, row.student_id, {
      enrollment_type: value
    })
    const target = students.value.find(item => item.student_id === row.student_id)
    if (target) {
      Object.assign(target, updated)
    }
    ElMessage.success(`已切换为${value === 'elective' ? '选修' : '必修'}`)
  } catch (error) {
    console.error('更新选课方式失败', error)
    await loadStudents()
  }
}

onMounted(() => {
  loadStudents()
})

watch(
  () => [selectedCourse.value?.id, userStore.userInfo?.id],
  () => {
    loadStudents()
  }
)
</script>

<style scoped>
.students-page {
  padding: 24px;
}

.page-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 24px;
}

.page-title {
  margin: 0 0 8px;
  font-size: 28px;
  color: #0f172a;
}

.page-subtitle {
  margin: 0;
  color: #64748b;
}

.info-alert {
  margin-bottom: 20px;
}

.card-header-block {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.card-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: flex-end;
  gap: 12px;
}

.card-actions :deep(.el-button + .el-button) {
  margin-left: 0;
}

.import-action-group {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
}

.template-links {
  display: flex;
  align-items: center;
  gap: 5px;
  font-size: 12px;
  color: #64748b;
}

.template-links :deep(.el-link) {
  font-size: 12px;
}

.template-separator {
  color: #cbd5e1;
}

.gpa-link {
  font-size: 15px;
  font-weight: 700;
}

.export-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 16px;
}

.export-search {
  max-width: 320px;
}

.export-selection-actions {
  display: flex;
  gap: 8px;
}

.export-selection-actions :deep(.el-button + .el-button) {
  margin-left: 0;
}

.export-tip {
  margin: 14px 0 0;
  color: #64748b;
  font-size: 13px;
}

.export-dialog-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  color: #475569;
}

.academic-record {
  min-height: 180px;
}

.academic-summary {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 20px;
  padding: 16px;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  background: #f8fafc;
}

.academic-summary > div {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.summary-label {
  color: #64748b;
  font-size: 13px;
}

.summary-gpa {
  color: #2563eb;
  font-size: 22px;
}

.gpa-rule-tip {
  margin: 14px 0 0;
  color: #64748b;
  font-size: 12px;
  line-height: 1.6;
}

.header-count {
  margin-left: 12px;
  color: #64748b;
}

.import-tip {
  margin: 0;
  color: #64748b;
  line-height: 1.6;
}

.hidden-file-input {
  display: none;
}

@media (max-width: 768px) {
  .page-header,
  .card-header {
    flex-direction: column;
    align-items: stretch;
  }

  .card-actions {
    justify-content: stretch;
  }

  .academic-summary {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .export-toolbar,
  .export-dialog-footer {
    align-items: stretch;
    flex-direction: column;
  }

  .export-search {
    max-width: none;
  }
}
</style>
