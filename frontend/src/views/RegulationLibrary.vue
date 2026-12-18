<script setup lang="ts">
import { computed, ref } from 'vue'
import { REGULATIONS, REGULATION_CATEGORIES } from '@/data/regulations'

// 法规库：纯前端浏览 14 条条例节选，支持类别与关键字过滤
const keyword = ref('')
const category = ref('')

const filtered = computed(() => {
  const text = keyword.value.trim().toLowerCase()
  return REGULATIONS.filter((item) => {
    const matchCategory = !category.value || item.categories.includes(category.value)
    if (!matchCategory) return false
    if (!text) return true
    const haystack = [
      item.clause_no,
      item.law_name,
      item.chapter,
      item.text,
      ...item.categories,
      ...item.keywords,
    ]
      .join(' ')
      .toLowerCase()
    return haystack.includes(text)
  })
})

function clearFilters(): void {
  keyword.value = ''
  category.value = ''
}
</script>

<template>
  <div>
    <h2 class="page-title">法规库</h2>
    <p class="page-subtitle">
      收录《宁夏黄河保护条例》节选 {{ REGULATIONS.length }} 条，按隐患类别与条款关键字浏览。
    </p>

    <div class="card filter-card">
      <div class="filters">
        <el-input
          v-model="keyword"
          placeholder="搜索条款编号、条文或关键词，如：排污口"
          clearable
          style="width: 320px"
        />
        <el-select v-model="category" placeholder="隐患类别" clearable style="width: 160px">
          <el-option v-for="name in REGULATION_CATEGORIES" :key="name" :label="name" :value="name" />
        </el-select>
        <el-button @click="clearFilters">清空筛选</el-button>
        <span class="count">当前显示 {{ filtered.length }} / {{ REGULATIONS.length }} 条</span>
      </div>
    </div>

    <div v-if="filtered.length" class="clause-grid">
      <article v-for="item in filtered" :key="item.clause_no" class="card clause-card">
        <div class="clause-head">
          <span class="clause-no">{{ item.clause_no }}</span>
          <span class="chapter">{{ item.chapter }}</span>
        </div>
        <div class="law-name">{{ item.law_name }}</div>
        <p class="clause-text">{{ item.text }}</p>
        <div class="tags">
          <el-tag v-for="name in item.categories" :key="name" size="small" effect="plain">
            {{ name }}
          </el-tag>
        </div>
        <div class="keywords">
          <span v-for="word in item.keywords" :key="word">#{{ word }}</span>
        </div>
      </article>
    </div>

    <div v-else class="card">
      <el-empty description="未找到匹配条款">
        <el-button @click="clearFilters">清空筛选</el-button>
      </el-empty>
    </div>
  </div>
</template>

<style scoped>
.filter-card {
  margin-bottom: 16px;
}

.filters {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.count {
  margin-left: auto;
  font-size: 12px;
  color: var(--ink-400);
}

.clause-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}

.clause-card {
  display: flex;
  flex-direction: column;
  gap: 9px;
  border-left: 3px solid var(--river-500);
}

.clause-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.clause-no {
  padding: 3px 12px;
  border-radius: 999px;
  background: var(--river-100);
  color: var(--river-700);
  font-size: 13px;
  font-weight: 700;
}

.chapter {
  font-size: 11px;
  color: var(--ink-400);
}

.law-name {
  font-size: 12px;
  color: var(--ink-600);
}

.clause-text {
  margin: 0;
  font-size: 14px;
  line-height: 1.8;
  color: var(--ink-900);
  text-align: justify;
}

.tags {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}

.keywords {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
  font-size: 11px;
  color: var(--ink-400);
}

@media (max-width: 900px) {
  .clause-grid {
    grid-template-columns: 1fr;
  }

  .count {
    margin-left: 0;
  }
}
</style>