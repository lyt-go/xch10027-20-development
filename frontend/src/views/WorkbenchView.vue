<template>
  <section class="page" :data-module="meta.key">
    <header class="page-head">
      <div>
        <h2>{{ meta.name }}</h2>
        <p class="page-desc">{{ meta.desc }}</p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate">
          登记{{ meta.entity }}
        </button>
        <button class="btn" data-testid="export" type="button" @click="exportRows">
          导出{{ meta.name }}清单
        </button>
      </div>
    </header>
    <!-- 跨模块数据看板: 仅特定模块展示 -->
    <div v-if="meta.key === 'station_register'" class="dashboard-panel">
      <h3 class="dash-title">海洋监测数据看板</h3>
      <div class="cross-chain-grid">
        <article class="chain-card" v-for="(chain, idx) in stationChains" :key="idx">
          <strong class="chain-label">{{ chain.label }}</strong>
          <span class="chain-value">{{ chain.value }}</span>
          <span class="chain-detail">{{ chain.detail }}</span>
        </article>
      </div>
    </div>
    <!-- 赤潮预警面板 -->
    <div v-if="meta.key === 'red_tide_alert'" class="redtide-panel">
      <h3 class="dash-title">赤潮预警实时状态</h3>
      <div class="redtide-header-bar">
        <div class="risk-badge" :class="redTideRisk">
          <span>总体风险: <strong>{{ redTideRisk === 'high' ? '高' : redTideRisk === 'medium' ? '中' : '低' }}</strong></span>
        </div>
        <span>活跃预警: <strong>{{ redTideData?.active_count ?? 0 }}</strong> / 总数: <strong>{{ redTideData?.total_alerts ?? 0 }}</strong></span>
      </div>
      <div v-if="redTideData?.risk_areas?.length" class="redtide-list">
        <article v-for="(area, idx) in redTideData.risk_areas" :key="idx" class="redtide-card" :class="area.severity === '严重' ? 'severe' : 'warning'">
          <div class="rt-area">
            <strong>{{ area.area }}</strong>
            <span class="rt-severity">{{ area.severity }}</span>
          </div>
          <span>藻种: {{ area.species }} | 密度: {{ area.density }}</span>
          <span>面积: {{ area.area_km2 }} | 持续: {{ area.days }}天</span>
          <span>水质记录: {{ area.quality_records }} | 营养盐: {{ area.nutrient_records }}</span>
        </article>
      </div>
    </div>
    <!-- 站点地图面板 -->
    <div v-if="meta.key === 'station_register'" class="station-map-panel">
      <h3 class="dash-title">监测站点分布地图</h3>
      <div class="station-map-grid">
        <article v-for="station in stationMapData?.stations" :key="station.station_id" class="station-card" :class="station.status === '运行中' ? 'active' : station.status === '已建站' ? 'built' : 'pending'">
          <div class="station-card-head">
            <strong>{{ station.station_name }}</strong>
            <span class="station-status-tag">{{ station.status }}</span>
          </div>
          <span class="station-coords">{{ station.coords || '未设置坐标' }}</span>
          <span>{{ station.sea_area }} | {{ station.station_type }}</span>
          <div class="station-data-grid">
            <span>水质: {{ station.water_quality }}</span>
            <span>营养盐: {{ station.nutrient }}</span>
            <span>海流: {{ station.current }}</span>
            <span>海气: {{ station.meteo }}</span>
            <span>设备: {{ station.equipment }}</span>
            <span>浮游: {{ station.plankton }}</span>
            <span>底栖: {{ station.benthos }}</span>
            <span>沉积: {{ station.sediment }}</span>
          </div>
          <span class="data-complete">数据完备度: {{ station.data_completeness }}</span>
          <span v-if="station.red_tide_risk" class="red-tide-warn">赤潮风险</span>
        </article>
      </div>
    </div>
    <!-- 海域健康判定待办面板：列出待确认判定单及缺哪些回执才能确认 -->
    <div v-if="meta.key === 'sea_area_health'" class="health-todo-panel">
      <h3 class="dash-title">健康判定续办待办</h3>
      <p v-if="!pendingHealthChecks.length" class="todo-empty">没有待确认的判定单，全部健康判定均已定稿。</p>
      <div v-else class="todo-grid">
        <article
          v-for="item in pendingHealthChecks"
          :key="String(item.id)"
          class="todo-card"
          :class="item.confirmable ? 'ready' : 'blocked'"
        >
          <div class="todo-head">
            <strong>{{ item.ticket }}</strong>
            <span class="todo-status">{{ item.confirmable ? '可确认' : '等待复测回执' }}</span>
          </div>
          <span>{{ item.station }} | 当前分级：<strong>{{ item.grade }}</strong></span>
          <span>采用溶氧：{{ item.dissolvedOxygen }}（{{ item.version }}） | 盐度：{{ item.salinity }}</span>
          <span v-if="item.waitingCount" class="todo-waiting">
            待回执 {{ item.waitingCount }} 条：
            <em v-for="(w, wi) in item.waiting" :key="String(wi)">{{ w['复测编号'] }}（{{ w['复测参数'] }} {{ w['复测读数'] }} {{ w['版本号'] }}）</em>
          </span>
          <span v-else class="todo-ok">证据链齐备，可执行确认结果</span>
          <div class="todo-actions">
            <button class="link" type="button" :data-testid="`detail-${item.id}`" @click="openDetail(Number(item.id))">查看采用单</button>
            <button class="link" type="button" @click="openModule('water_quality_retest')">前往复测办理</button>
          </div>
        </article>
      </div>
    </div>
    <div class="stat-row">
      <article v-for="item in stats" :key="item.label" class="stat-card">
        <span class="stat-label">{{ item.label }}</span>
        <strong class="stat-value">{{ item.value }}</strong>
      </article>
    </div>
    <p class="status-legend">
      <span v-for="item in statusSummary" :key="item.status" class="legend-item">
        {{ item.status }}：{{ item.count }}
      </span>
    </p>
    <form class="filter-bar" @submit.prevent="reload">
      <label v-for="field in filterFields" :key="field" class="filter-item">
        <span>{{ field }}</span>
        <input v-model="filters[field]" :data-testid="`filter-${field}`" :placeholder="`按${field}检索`" />
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form><div class="table-scroll"><table class="data-table">
      <thead>
        <tr>
          <th v-for="column in meta.fields" :key="column">{{ column }}</th>
          <th>当前状态</th>
          <th>跨模块链接</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="String(row.id)" :data-testid="`row-${row.id}`" :data-status="String(row.status)">
          <td v-for="column in meta.fields" :key="column">{{ row[column] ?? '—' }}</td>
          <td>{{ row.status }}</td>
          <td class="cross-links-cell"><span class="cross-link-tag" v-for="(link, lk) in extractCrossLinks(row)" :key="String(lk)">{{ link }}</span></td>
          <td class="row-actions">
            <button
              class="link"
              type="button"
              :data-testid="`open-detail-${row.id}`"
              @click="openDetail(Number(row.id))"
            >
              详情
            </button>
            <button
              v-for="action in meta.actions"
              :key="action"
              class="link"
              type="button"
              :data-testid="`action-${row.id}-${action}`"
              @click="runAction(action, row)"
            >
              {{ action }}
            </button>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td :colspan="meta.fields.length + 3" class="empty-state">
            暂无{{ meta.name }}数据，可先登记{{ meta.entity }}
          </td>
        </tr>
      </tbody>
    </table></div>
    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记{{ meta.entity }}</h3>
        <label v-for="field in meta.fields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="createValues[field]" :data-testid="`create-${field}`" :required="meta.fields.slice(0, 3).includes(field)" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <div v-if="showDetail" class="modal-backdrop" data-testid="detail-modal" @click.self="closeDetail">
      <section class="modal detail-modal">
        <header class="detail-head">
          <h3>{{ meta.entity }}详情</h3>
          <button class="btn ghost" type="button" @click="closeDetail">关闭</button>
        </header>
        <p v-if="detailLoading" class="detail-loading">正在读取详情…</p>
        <template v-else-if="detailRow">
          <dl class="detail-fields">
            <template v-for="field in meta.fields" :key="field">
              <div v-if="detailRow[field] !== undefined && detailRow[field] !== ''" class="detail-field">
                <dt>{{ field }}</dt>
                <dd>{{ detailRow[field] }}</dd>
              </div>
            </template>
            <div class="detail-field">
              <dt>当前状态</dt>
              <dd>{{ detailRow.status }}</dd>
            </div>
          </dl>

          <!-- 水质监测：复测版本链与旧值留存 -->
          <div v-if="meta.key === 'water_quality'" class="detail-section">
            <h4>复测版本与生效值</h4>
            <p v-if="!detailRow['_复测版本链']?.length" class="todo-empty">该采样记录暂无复测，各参数均沿用原条目。</p>
            <table v-else class="data-table inner-table">
              <thead>
                <tr><th>版本</th><th>复测参数</th><th>原读数</th><th>复测读数</th><th>状态</th><th>复测日期</th></tr>
              </thead>
              <tbody>
                <tr v-for="v in detailRow['_复测版本链']" :key="String(v.id)">
                  <td>{{ v['版本号'] }}</td>
                  <td>{{ v['复测参数'] }}</td>
                  <td>{{ v['原读数'] }}</td>
                  <td>{{ v['复测读数'] }}</td>
                  <td>{{ v.status }}</td>
                  <td>{{ v['复测日期'] }}</td>
                </tr>
              </tbody>
            </table>
            <h4>各参数当前生效值（旧测量留存可回查）</h4>
            <ul class="trace-list">
              <li v-for="(trace, param) in detailRow['_version_trace']" :key="String(param)">
                <strong>{{ param }}</strong>：当前 {{ trace.value }}
                <span class="trace-meta">来源 {{ trace.source }}（{{ trace.version }}）</span>
                <span v-if="trace.superseded" class="trace-old">原测量 {{ trace.original_value }} 已留存</span>
                <span v-else class="trace-keep">沿用原条目</span>
              </li>
            </ul>
          </div>

          <!-- 水质复测版本：版本链与当前生效对照 -->
          <div v-if="meta.key === 'water_quality_retest'" class="detail-section">
            <h4>版本链与生效情况</h4>
            <p class="todo-empty">
              当前生效读数：{{ detailRow['_当前生效读数'] ?? '—' }}（{{ detailRow['_当前生效版本'] ?? '—' }}）；
              原读数留存：{{ detailRow['_原读数留存'] ?? '—' }}
            </p>
            <p class="todo-empty">版本链：{{ detailRow['_版本链'] }}</p>
            <p class="todo-empty">复测只替代「{{ detailRow['监测站点'] }}」的「{{ detailRow['复测参数'] }}」，同一水样其它参数与邻近站记录不受影响。</p>
            <div class="todo-actions">
              <button class="btn" type="button" @click="openModule('water_quality')">打开水质监测原请求</button>
            </div>
          </div>

          <!-- 海域健康判定：健康判定采用单回查 -->
          <div v-if="meta.key === 'sea_area_health'" class="detail-section">
            <h4>健康判定采用单（证据冻结）</h4>
            <div v-if="detailEvidence?.found" class="evidence-box">
              <p class="todo-empty">
                定稿/在办分级：<strong>{{ detailEvidence.entry['健康分级'] }}</strong>；
                采用溶氧 {{ detailEvidence.entry['采用溶解氧'] }}（{{ detailEvidence.entry['证据版本'] }}）；
                盐度 {{ detailEvidence.entry['采用盐度'] }}
              </p>
              <h5>复测来源版本链</h5>
              <p v-if="!detailEvidence.retest_chain.length" class="todo-empty">无复测，全部取自原始水质条目。</p>
              <table v-else class="data-table inner-table">
                <thead>
                  <tr><th>复测编号</th><th>版本</th><th>参数</th><th>复测读数</th><th>状态</th></tr>
                </thead>
                <tbody>
                  <tr v-for="v in detailEvidence.retest_chain" :key="String(v.id)">
                    <td>{{ v['复测编号'] }}</td>
                    <td>{{ v['版本号'] }}</td>
                    <td>{{ v['复测参数'] }}</td>
                    <td>{{ v['复测读数'] }}</td>
                    <td>{{ v.status }}</td>
                  </tr>
                </tbody>
              </table>
              <h5>当前生效值对照（续办核对）</h5>
              <ul class="trace-list">
                <li v-for="(trace, param) in detailEvidence.current_effective_values" :key="String(param)">
                  <strong>{{ param }}</strong>：当前 {{ trace.value }}
                  <span class="trace-meta">{{ trace.source }}（{{ trace.version }}）</span>
                  <span v-if="trace.superseded" class="trace-old">原值 {{ trace.original_value }} 已留存</span>
                </li>
              </ul>
              <h5>本轮确认卡点</h5>
              <p v-if="detailPreview?.confirmable" class="todo-ok">证据链齐备，可执行「确认结果」。</p>
              <p v-else class="todo-waiting">
                尚有 {{ detailPreview?.pending_retests?.length ?? 0 }} 条复测回执未下达，确认前不收取半套更正。
              </p>
            </div>
            <div class="todo-actions">
              <button class="btn" type="button" @click="openModule('water_quality_retest')">前往水质复测办理</button>
              <button class="btn" type="button" @click="openModule('water_quality')">查看水质采样记录</button>
            </div>
          </div>
        </template>
      </section>
    </div>

    <footer class="page-foot">
      <span>共 {{ total }} 条{{ meta.name }}记录</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { useWorkbench } from '@/composables/useWorkbench'

const props = defineProps<{ moduleKey: string }>()

const {
  meta,
  rows,
  total,
  errorMessage,
  filters,
  filterFields,
  showCreate,
  creating,
  createValues,
  showDetail,
  detailLoading,
  detailRow,
  detailEvidence,
  detailPreview,
  stationMapData,
  redTideData,
  redTideRisk,
  stats,
  stationChains,
  statusSummary,
  pendingHealthChecks,
  extractCrossLinks,
  resetFilters,
  exportRows,
  openCreate,
  submitCreate,
  runAction,
  openDetail,
  closeDetail,
  openModule,
  reload,
} = useWorkbench(props.moduleKey)
</script>

<style scoped>
.dashboard-panel,
.redtide-panel,
.station-map-panel {
  background: linear-gradient(135deg, #e8f4fd 0%, #f0f8ff 100%);
  border: 1px solid #bdd7ee;
  border-radius: 8px;
  padding: 16px;
  margin-bottom: 16px;
}
.dash-title {
  margin: 0 0 12px;
  font-size: 15px;
  color: #1a5276;
  border-bottom: 2px solid #3498db;
  padding-bottom: 6px;
}
.cross-chain-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 10px;
}
.chain-card {
  background: #fff;
  border-radius: 6px;
  padding: 10px 12px;
  border-left: 3px solid #3498db;
}
.chain-label {
  font-size: 13px;
  color: #555;
}
.chain-value {
  display: block;
  font-size: 20px;
  font-weight: 700;
  color: #1a5276;
  margin: 4px 0;
}
.chain-detail {
  font-size: 11px;
  color: #888;
}
.redtide-header-bar {
  display: flex;
  gap: 16px;
  margin-bottom: 10px;
  align-items: center;
}
.risk-badge {
  padding: 4px 12px;
  border-radius: 4px;
  font-size: 13px;
}
.risk-badge.high { background: #fde8e8; color: #c0392b; border: 1px solid #e74c3c; }
.risk-badge.medium { background: #fef5e7; color: #e67e22; border: 1px solid #f39c12; }
.risk-badge.low { background: #e8f8f0; color: #27ae60; border: 1px solid #2ecc71; }
.redtide-list {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: 8px;
}
.redtide-card {
  background: #fff;
  border-radius: 5px;
  padding: 10px;
  font-size: 12px;
  display: flex;
  flex-direction: column;
  gap: 3px;
}
.redtide-card.severe { border-left: 3px solid #e74c3c; }
.redtide-card.warning { border-left: 3px solid #f39c12; }
.rt-area { display: flex; justify-content: space-between; }
.rt-severity { font-size: 11px; padding: 1px 6px; border-radius: 3px; }
.severe .rt-severity { background: #fde8e8; color: #c0392b; }
.warning .rt-severity { background: #fef5e7; color: #e67e22; }
.station-map-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 10px;
}
.station-card {
  background: #fff;
  border-radius: 6px;
  padding: 10px;
  font-size: 12px;
  display: flex;
  flex-direction: column;
  gap: 3px;
}
.station-card.active { border-left: 3px solid #27ae60; }
.station-card.built { border-left: 3px solid #3498db; }
.station-card.pending { border-left: 3px solid #95a5a6; }
.station-card-head { display: flex; justify-content: space-between; align-items: center; }
.station-status-tag {
  font-size: 10px;
  padding: 1px 6px;
  border-radius: 3px;
}
.active .station-status-tag { background: #e8f8f0; color: #27ae60; }
.built .station-status-tag { background: #e8f4fd; color: #3498db; }
.pending .station-status-tag { background: #f5f5f5; color: #7f8c8d; }
.station-coords { color: #888; font-size: 11px; }
.station-data-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 2px 6px;
  font-size: 10px;
  color: #666;
}
.data-complete { color: #3498db; font-weight: 600; font-size: 11px; }
.red-tide-warn {
  background: #fde8e8;
  color: #c0392b;
  padding: 2px 6px;
  border-radius: 3px;
  font-size: 10px;
  display: inline-block;
  width: fit-content;
}
.cross-link-tag {
  display: inline-block;
  background: #e8f4fd;
  color: #2980b9;
  font-size: 10px;
  padding: 1px 5px;
  margin: 1px 2px;
  border-radius: 3px;
  white-space: nowrap;
}
.cross-links-cell {
  max-width: 180px;
  overflow: hidden;
}
.cross-links-cell .cross-link-tag {
  display: block;
  margin: 1px 0;
}
.health-todo-panel {
  background: linear-gradient(135deg, #fdf2e9 0%, #fef9f3 100%);
  border: 1px solid #f0c9a8;
  border-radius: 8px;
  padding: 16px;
  margin-bottom: 16px;
}
.todo-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 10px;
}
.todo-card {
  background: #fff;
  border-radius: 6px;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 12px;
}
.todo-card.blocked { border-left: 3px solid #e67e22; }
.todo-card.ready { border-left: 3px solid #27ae60; }
.todo-head { display: flex; justify-content: space-between; align-items: center; }
.todo-status {
  font-size: 11px;
  padding: 1px 8px;
  border-radius: 3px;
  background: #fdebd0;
  color: #d35400;
}
.todo-card.ready .todo-status { background: #e8f8f0; color: #27ae60; }
.todo-waiting { color: #c0392b; }
.todo-waiting em {
  font-style: normal;
  background: #fde8e8;
  border-radius: 3px;
  padding: 0 4px;
  margin-right: 4px;
}
.todo-ok { color: #27ae60; font-weight: 600; }
.todo-empty { color: #888; font-size: 12px; margin: 4px 0; }
.todo-actions { display: flex; gap: 8px; margin-top: 6px; flex-wrap: wrap; }
.detail-modal {
  max-width: 820px;
  width: min(820px, 92vw);
  max-height: 86vh;
  overflow-y: auto;
}
.detail-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  border-bottom: 2px solid #3498db;
  padding-bottom: 8px;
  margin-bottom: 12px;
}
.detail-head h3 { margin: 0; color: #1a5276; }
.detail-loading { color: #888; }
.detail-fields {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: 8px 16px;
  margin: 0 0 12px;
}
.detail-field { display: flex; flex-direction: column; gap: 2px; }
.detail-field dt { font-size: 11px; color: #888; }
.detail-field dd { margin: 0; font-size: 13px; color: #222; word-break: break-all; }
.detail-section {
  border-top: 1px solid #eee;
  padding-top: 10px;
  margin-top: 10px;
}
.detail-section h4 {
  margin: 8px 0;
  font-size: 14px;
  color: #1a5276;
}
.detail-section h5 {
  margin: 10px 0 4px;
  font-size: 13px;
  color: #555;
}
.inner-table { font-size: 12px; }
.trace-list {
  list-style: none;
  padding: 0;
  margin: 4px 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 12px;
}
.trace-meta { color: #2980b9; margin-left: 6px; }
.trace-old { color: #c0392b; margin-left: 6px; }
.trace-keep { color: #7f8c8d; margin-left: 6px; }
.evidence-box {
  background: #f8fbff;
  border: 1px solid #d6eaf8;
  border-radius: 6px;
  padding: 10px 12px;
}
</style>