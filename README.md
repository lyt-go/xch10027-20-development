# 海洋环境监测数据分析系统

海洋学家、监测工程师和数据分析师共同管理海洋监测站点，记录水质与生物多样性数据，分析生态环境变化趋势后按监测周期编制评估报告。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 站点登记 | `station_register` | 监测站点 | 站点编号、站点名称、所属海域 |
| 水质监测 | `water_quality` | 水质数据 | 监测站点、水温读数、盐度读数 |
| 水质复测版本 | `water_quality_retest` | 水质复测版本 | 关联样品编号、复测参数、原读数、复测读数、版本号 |
| 海域健康判定 | `sea_area_health` | 海域健康判定（健康判定采用单） | 判定单号、健康分级、采用溶解氧、采用盐度、证据版本 |
| 浮游生物调查 | `plankton_survey` | 浮游生物记录 | 调查站点、网具型号、采样深度 |
| 底栖生物调查 | `benthos_survey` | 底栖生物记录 | 调查站点、底质类型、采样工具 |
| 沉积物分析 | `sediment_analysis` | 沉积物样品 | 采样站点、采样深度、粒度组成 |
| 营养盐监测 | `nutrient_monitor` | 营养盐数据 | 监测站点、硝酸盐浓度、磷酸盐浓度 |
| 赤潮预警 | `red_tide_alert` | 赤潮记录 | 发生海域、优势藻种、藻密度 |
| 海气观测 | `meteorological_obs` | 气象数据 | 观测站点、风速读数、风向数据 |
| 海流测量 | `current_measure` | 海流数据 | 测量站点、流速数据、流向数据 |
| 生物多样性评估 | `biodiversity_index` | 评估记录 | 评估区域、Shannon指数、Simpson指数 |
| 污染源排查 | `pollution_source` | 排查记录 | 排查区域、污染类型、疑似来源 |
| 栖息地制图 | `habitat_map` | 栖息地图层 | 图层名称、覆盖海域、底质类型 |
| 设备部署 | `equipment_deploy` | 设备记录 | 设备编号、设备类型、部署站点 |
| 数据校准 | `data_calibration` | 校准记录 | 仪器编号、校准项目、标准值 |
| 调查航次 | `research_voyage` | 航次档案 | 航次编号、调查海域、起止日期 |
| 模型模拟 | `model_simulation` | 模拟记录 | 模拟主题、模型类型、输入参数 |
| 评价报告 | `assessment_report` | 报告档案 | 报告标题、监测周期、评价海域 |
| 协作单位 | `cooperation_unit` | 协作档案 | 单位名称、协作内容、协作周期 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 水质复测版本与海域健康判定

水质复测按「版本」办理，海域健康判定按「健康判定采用单」办理，二者通过
`app/services/water_evidence.py` 共享同一套证据解析规则：

- **复测只替代指定采样点和参数**：`water_quality_retest` 每条复测绑定原水质记录
  （样品编号）与单个复测参数，登记时校验采样点一致、参数合法，并自动递增版本号
  （原始记录占 V1，之后 V2、V3……）。「确认回执」后该参数的当前生效值切换到复测读数；
  同一水样的其它参数（如盐度）与邻近站记录仍沿各自原条目。
- **旧测量保留可回查、不进当前趋势**：被替代的读数保留在原水质条目和复测版本链中，
  详情页可回查；当前趋势（`time_series_quality`、`water-quality-trend`）只画各参数的
  生效版本，旧值不重复入图。
- **健康判定采用单冻结证据**：在 `sea_area_health` 提交评级（如 H31）时，服务冻结一份
  当时可查的水质证据快照，分级与具体数字逐参数记录来源和版本，保证同一轮判定来自同一份
  证据；请求中手工夹带的分级/读数一律以快照为准。
- **不收取半套更正**：待确认期间若关联样品存在「待回执」复测，「确认结果」会被拒绝并提示
  先办回执；回执齐备后续办时采用单自动刷新为最新生效证据再定稿。已定稿判定与复测来源永久留存。
- 回查接口：`GET /api/analysis/health-rating/preview`（评级预览与卡点）、
  `GET /api/analysis/health-rating/{ticket}/evidence`（采用单、版本链与当前生效值对照）。
