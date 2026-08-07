<template>
  <div class="my-grades-page">
    <div class="page-header">
      <div>
        <h1 class="page-title">我的成绩</h1>
        <p class="page-subtitle">
          {{ studentSummary }}
        </p>
      </div>
      <el-button :loading="loading" @click="loadGrades">刷新成绩</el-button>
    </div>

    <el-skeleton :loading="loading" animated :rows="8">
      <template v-if="record">
        <section class="stats-grid">
          <article class="stat-card stat-card-primary">
            <span>当前学分绩点</span>
            <strong>{{ formatGpa(record.gpa) }}</strong>
            <small>4.0 绩点制</small>
          </article>
          <article class="stat-card">
            <span>已出成绩</span>
            <strong>{{ record.graded_course_count }}</strong>
            <small>门课程</small>
          </article>
          <article class="stat-card">
            <span>全部课程</span>
            <strong>{{ record.total_course_count }}</strong>
            <small>门课程</small>
          </article>
          <article class="stat-card">
            <span>成绩完成度</span>
            <strong>{{ gradeCompletionRate }}%</strong>
            <small>最终成绩录入比例</small>
          </article>
        </section>

        <el-alert
          title="绩点计算说明"
          description="当前系统尚未设置课程学分权重，因此学分绩点按所有已录入最终成绩的课程等权平均计算；未出成绩的课程暂不计入。"
          type="info"
          :closable="false"
          show-icon
          class="calculation-alert"
        />

        <el-card shadow="never" class="grades-card">
          <template #header>
            <div class="card-header">
              <div>
                <strong>全部课程成绩</strong>
                <span>共 {{ filteredCourses.length }} 门</span>
              </div>
              <el-select v-model="semesterFilter" clearable placeholder="全部学期" class="semester-filter">
                <el-option v-for="semester in semesters" :key="semester" :label="semester" :value="semester" />
              </el-select>
            </div>
          </template>

          <el-table :data="filteredCourses" empty-text="暂无课程">
            <el-table-column prop="subject_name" label="课程" min-width="190">
              <template #default="{ row }">
                <div class="course-name-cell">
                  <strong>{{ row.subject_name }}</strong>
                  <el-tag size="small" :type="row.course_type === 'elective' ? 'warning' : 'primary'">
                    {{ row.course_type === 'elective' ? '选修' : '必修' }}
                  </el-tag>
                </div>
              </template>
            </el-table-column>
            <el-table-column prop="semester" label="学期" min-width="160" />
            <el-table-column label="任课老师" min-width="140">
              <template #default="{ row }">{{ row.teacher_name || '未分配' }}</template>
            </el-table-column>
            <el-table-column label="最终成绩" width="130" align="center">
              <template #default="{ row }">
                <span v-if="hasGrade(row.final_score)" class="score-value" :class="scoreClass(row.final_score)">
                  {{ formatScore(row.final_score) }}
                </span>
                <el-tag v-else type="info">暂未录入</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="课程绩点" width="120" align="center">
              <template #default="{ row }">
                <strong v-if="hasGrade(row.grade_point)" class="grade-point">
                  {{ Number(row.grade_point).toFixed(1) }}
                </strong>
                <span v-else class="muted-text">--</span>
              </template>
            </el-table-column>
            <el-table-column label="课程状态" width="110" align="center">
              <template #default="{ row }">
                <el-tag :type="row.status === 'completed' ? 'info' : 'success'">
                  {{ row.status === 'completed' ? '已结束' : '进行中' }}
                </el-tag>
              </template>
            </el-table-column>
          </el-table>
        </el-card>
      </template>
    </el-skeleton>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'

import api from '@/api'

const loading = ref(false)
const record = ref(null)
const semesterFilter = ref('')

const studentSummary = computed(() => {
  if (!record.value) return '查看所有课程的最终成绩和当前绩点。'
  const identity = [record.value.student_no, record.value.class_name].filter(Boolean).join(' · ')
  return `${record.value.student_name}${identity ? ` · ${identity}` : ''}`
})

const semesters = computed(() =>
  [...new Set((record.value?.courses || []).map(item => item.semester).filter(Boolean))]
    .sort((left, right) => right.localeCompare(left, 'zh-CN', { numeric: true }))
)

const filteredCourses = computed(() => {
  const courses = record.value?.courses || []
  if (!semesterFilter.value) return courses
  return courses.filter(item => item.semester === semesterFilter.value)
})

const gradeCompletionRate = computed(() => {
  if (!record.value?.total_course_count) return 0
  return Math.round((record.value.graded_course_count / record.value.total_course_count) * 100)
})

const hasGrade = value => value !== null && value !== undefined
const formatGpa = value => (hasGrade(value) ? Number(value).toFixed(2) : '--')
const formatScore = value => (Number.isInteger(Number(value)) ? Number(value).toFixed(0) : Number(value).toFixed(1))
const scoreClass = score => {
  if (Number(score) >= 85) return 'score-excellent'
  if (Number(score) >= 60) return 'score-pass'
  return 'score-fail'
}

const loadGrades = async () => {
  loading.value = true
  try {
    record.value = await api.students.getMyGrades()
    if (semesterFilter.value && !semesters.value.includes(semesterFilter.value)) {
      semesterFilter.value = ''
    }
  } finally {
    loading.value = false
  }
}

onMounted(loadGrades)
</script>

<style scoped>
.my-grades-page {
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
  margin: 0;
  color: #0f172a;
  font-size: 28px;
}

.page-subtitle {
  margin: 8px 0 0;
  color: #64748b;
}

.stats-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 16px;
  margin-bottom: 20px;
}

.stat-card {
  display: flex;
  min-height: 126px;
  flex-direction: column;
  justify-content: center;
  padding: 20px;
  border: 1px solid #e2e8f0;
  border-radius: 18px;
  background: #fff;
  box-shadow: 0 14px 34px rgba(15, 23, 42, 0.06);
}

.stat-card span,
.stat-card small {
  color: #64748b;
}

.stat-card strong {
  margin: 6px 0 2px;
  color: #0f172a;
  font-size: 30px;
}

.stat-card-primary {
  border-color: #bfdbfe;
  background: linear-gradient(135deg, #eff6ff 0%, #ffffff 100%);
}

.stat-card-primary strong {
  color: #2563eb;
}

.calculation-alert {
  margin-bottom: 20px;
}

.grades-card {
  border-radius: 18px;
}

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.card-header > div {
  display: flex;
  align-items: baseline;
  gap: 10px;
}

.card-header span,
.muted-text {
  color: #94a3b8;
}

.semester-filter {
  width: 190px;
}

.course-name-cell {
  display: flex;
  align-items: center;
  gap: 10px;
}

.score-value,
.grade-point {
  font-size: 16px;
  font-weight: 700;
}

.score-excellent,
.grade-point {
  color: #059669;
}

.score-pass {
  color: #2563eb;
}

.score-fail {
  color: #dc2626;
}

@media (max-width: 960px) {
  .stats-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 640px) {
  .my-grades-page {
    padding: 16px;
  }

  .page-header,
  .card-header {
    flex-direction: column;
    align-items: stretch;
  }

  .stats-grid {
    grid-template-columns: 1fr;
  }

  .semester-filter {
    width: 100%;
  }
}
</style>
