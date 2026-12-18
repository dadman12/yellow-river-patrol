<script setup lang="ts">
import { computed } from 'vue'

// 宁夏黄河示意地图：SVG 自绘，融入贺兰山、黄河几字弯、沙坡头、水车与岩画元素
interface MapPoint {
  id: string
  location: string
  risk: string
  time: string
}

const props = defineProps<{ points: MapPoint[] }>()
const emit = defineEmits<{ (event: 'select', id: string): void }>()

const REGIONS = [
  { name: '石嘴山', x: 150, y: 64, aliases: ['石嘴山', '大武口'] },
  { name: '惠农', x: 178, y: 42, aliases: ['惠农'] },
  { name: '平罗', x: 190, y: 98, aliases: ['平罗', '陶乐'] },
  { name: '贺兰', x: 198, y: 132, aliases: ['贺兰'] },
  { name: '银川', x: 212, y: 160, aliases: ['银川', '兴庆', '金凤', '西夏'] },
  { name: '永宁', x: 204, y: 186, aliases: ['永宁'] },
  { name: '灵武', x: 240, y: 192, aliases: ['灵武'] },
  { name: '青铜峡', x: 222, y: 222, aliases: ['青铜峡'] },
  { name: '吴忠', x: 242, y: 248, aliases: ['吴忠', '利通', '红寺堡'] },
  { name: '中宁', x: 194, y: 280, aliases: ['中宁'] },
  { name: '中卫', x: 160, y: 302, aliases: ['中卫', '沙坡头'] },
]

const RISK_COLORS: Record<string, string> = {
  高: '#a8322a',
  中: '#c07a1e',
  低: '#c8a15b',
  无: '#7d8f97',
}

function hashOffset(seed: string): number {
  let hash = 0
  for (let index = 0; index < seed.length; index += 1) {
    hash = (hash * 31 + seed.charCodeAt(index)) % 997
  }
  return (hash % 13) - 6
}

const placed = computed(() => {
  const result: Array<MapPoint & { x: number; y: number; region: string }> = []
  for (const point of props.points) {
    const region = REGIONS.find((item) =>
      item.aliases.some((alias) => (point.location || '').includes(alias)),
    )
    if (!region) continue
    result.push({
      ...point,
      region: region.name,
      x: region.x + hashOffset(point.id),
      y: region.y + hashOffset(point.location + point.id),
    })
  }
  return result
})

const unmatchedCount = computed(() => props.points.length - placed.value.length)

function fill(risk: string): string {
  return RISK_COLORS[risk] || RISK_COLORS['无']
}
</script>

<template>
  <div class="map-wrap">
    <svg class="river-map" viewBox="0 0 760 340" role="img" aria-label="宁夏黄河示意地图">
      <defs>
        <linearGradient id="riverGradient" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stop-color="#7fb3c9" />
          <stop offset="58%" stop-color="#3d6b7d" />
          <stop offset="100%" stop-color="#c8a15b" />
        </linearGradient>
        <linearGradient id="sandGradient" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="rgba(245, 236, 220, 0.3)" />
          <stop offset="100%" stop-color="rgba(200, 161, 91, 0.18)" />
        </linearGradient>
      </defs>

      <!-- 沙坡头沙丘底纹 -->
      <path
        class="dune-back"
        d="M0 306 C 110 268, 210 326, 356 292 S 620 262, 760 302 L760 340 L0 340 Z"
      />

      <!-- 宁夏轮廓示意 -->
      <path
        class="region-shape"
        d="M62 74 L150 34 L226 46 L318 34 L410 46 L492 78 L534 132 L512 202 L470 268 L392 306 L292 312 L206 330 L126 300 L74 246 L48 178 Z"
      />

      <!-- 贺兰山 -->
      <path
        class="helan"
        d="M86 120 L112 84 L134 104 L156 70 L180 100 L202 78 L226 108 L248 90 L266 118"
      />
      <text class="geo-label" x="132" y="138">贺兰山</text>

      <!-- 黄河几字弯 -->
      <path
        class="river-glow"
        d="M146 30 C 248 58, 208 122, 234 160 C 266 204, 214 252, 184 314"
      />
      <path
        class="river-line"
        d="M146 30 C 248 58, 208 122, 234 160 C 266 204, 214 252, 184 314"
        stroke="url(#riverGradient)"
      />
      <text class="river-label" x="246" y="196" transform="rotate(-58 246 196)">黄 河</text>

      <!-- 沙坡头沙丘 -->
      <path class="dune-front" d="M92 306 C 118 286, 148 318, 178 300 S 212 286, 236 308" />
      <text class="geo-label" x="126" y="330">沙坡头</text>

      <!-- 黄河水车 -->
      <g class="waterwheel" transform="translate(300 212)">
        <circle r="12" />
        <circle r="3" />
        <line x1="0" y1="-12" x2="0" y2="12" />
        <line x1="-12" y1="0" x2="12" y2="0" />
        <line x1="-8.5" y1="-8.5" x2="8.5" y2="8.5" />
        <line x1="8.5" y1="-8.5" x2="-8.5" y2="8.5" />
        <path d="M-4 12 l4 10 l4 -10" />
      </g>
      <text class="geo-label" x="316" y="222">水车</text>

      <!-- 贺兰山岩画太阳 -->
      <g class="rock-sun" transform="translate(690 46)">
        <circle r="14" />
        <circle r="4" fill="currentColor" stroke="none" />
        <g>
          <line x1="0" y1="-18" x2="0" y2="-26" />
          <line x1="0" y1="18" x2="0" y2="26" />
          <line x1="-18" y1="0" x2="-26" y2="0" />
          <line x1="18" y1="0" x2="26" y2="0" />
          <line x1="-13" y1="-13" x2="-18" y2="-18" />
          <line x1="13" y1="-13" x2="18" y2="-18" />
          <line x1="-13" y1="13" x2="-18" y2="18" />
          <line x1="13" y1="13" x2="18" y2="18" />
        </g>
      </g>

      <!-- 区县参考点 -->
      <g v-for="region in REGIONS" :key="region.name">
        <circle class="region-dot" :cx="region.x" :cy="region.y" r="2.6" />
        <text class="region-label" :x="region.x + 6" :y="region.y + 3">{{ region.name }}</text>
      </g>

      <!-- 巡护点位 -->
      <g
        v-for="point in placed"
        :key="point.id"
        class="point"
        tabindex="0"
        @click="emit('select', point.id)"
        @keyup.enter="emit('select', point.id)"
      >
        <circle class="point-halo" :cx="point.x" :cy="point.y" r="12" :fill="fill(point.risk)" />
        <circle
          :cx="point.x"
          :cy="point.y"
          r="5.5"
          :fill="fill(point.risk)"
          stroke="#fffdf9"
          stroke-width="1.6"
        />
        <title>{{ point.region }}｜{{ point.location }}｜{{ point.risk }}风险｜{{ point.time }}</title>
      </g>

      <text v-if="!placed.length" class="empty-tip" x="380" y="180">
        暂无已匹配区县的巡护点位
      </text>
    </svg>

    <div class="map-footer">
      <div class="legend">
        <span><i class="dot high"></i>高风险</span>
        <span><i class="dot mid"></i>中风险</span>
        <span><i class="dot low"></i>低风险</span>
        <span><i class="dot none"></i>无风险</span>
        <span class="decor"><i class="decor-icon">◎</i>岩画</span>
        <span class="decor"><i class="decor-icon">✳</i>水车</span>
      </div>
      <span v-if="unmatchedCount" class="unmatched">
        另有 {{ unmatchedCount }} 条记录未匹配区县
      </span>
      <span class="note">宁夏黄河示意 · 非地理精确位置</span>
    </div>
  </div>
</template>

<style scoped>
.map-wrap {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.river-map {
  width: 100%;
  height: auto;
  border-radius: 8px;
  background:
    linear-gradient(180deg, rgba(245, 236, 220, 0.45), rgba(251, 248, 242, 0.2)),
    radial-gradient(circle at 72% 18%, rgba(200, 161, 91, 0.12), transparent 46%);
}

.dune-back {
  fill: url(#sandGradient);
}

.region-shape {
  fill: rgba(245, 236, 220, 0.5);
  stroke: #d9c8a6;
  stroke-width: 1.2;
  stroke-dasharray: 5 4;
}

.helan {
  fill: none;
  stroke: rgba(35, 69, 86, 0.38);
  stroke-width: 2.2;
  stroke-linejoin: round;
}

.river-glow {
  fill: none;
  stroke: rgba(200, 161, 91, 0.18);
  stroke-width: 15;
  stroke-linecap: round;
}

.river-line {
  fill: none;
  stroke-width: 7;
  stroke-linecap: round;
  opacity: 0.92;
}

.dune-front {
  fill: none;
  stroke: rgba(200, 161, 91, 0.5);
  stroke-width: 1.8;
}

.geo-label {
  font-family: 'KaiTi', 'STKaiti', serif;
  font-size: 11px;
  letter-spacing: 1px;
  fill: #a08c6b;
}

.river-label {
  font-family: 'KaiTi', 'STKaiti', serif;
  font-size: 13px;
  letter-spacing: 3px;
  fill: rgba(169, 116, 63, 0.78);
}

.waterwheel {
  fill: none;
  stroke: rgba(169, 116, 63, 0.48);
  stroke-width: 1.6;
}

.rock-sun {
  fill: none;
  stroke: rgba(169, 116, 63, 0.32);
  stroke-width: 1.6;
}

.region-dot {
  fill: #a08c6b;
  opacity: 0.5;
}

.region-label {
  font-size: 10px;
  fill: #8a7a62;
}

.point {
  cursor: pointer;
}

.point-halo {
  opacity: 0.16;
}

.point:hover .point-halo {
  opacity: 0.36;
}

.empty-tip {
  font-size: 12px;
  fill: #9a8e7c;
  text-anchor: middle;
}

.map-footer {
  display: flex;
  align-items: center;
  gap: 14px;
  flex-wrap: wrap;
  font-size: 11px;
  color: var(--ink-400);
}

.legend {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
}

.legend span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  display: inline-block;
}

.dot.high {
  background: #a8322a;
}

.dot.mid {
  background: #c07a1e;
}

.dot.low {
  background: #c8a15b;
}

.dot.none {
  background: #7d8f97;
}

.decor {
  color: var(--gold-700);
}

.decor-icon {
  font-style: normal;
  font-size: 11px;
}

.unmatched {
  color: var(--warning);
}

.note {
  margin-left: auto;
}
</style>